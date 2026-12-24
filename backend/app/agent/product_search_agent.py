from __future__ import annotations

import asyncio
import re
import time
from typing import Any
from urllib.parse import quote, urlparse

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from app.crawling.crawl_and_index import load_raw_items_cache
from app.domain.product_parsing import (
    collect_product_filter_diagnostics,
    dedupe_extracted_series,
    extract_product_items,
)
from app.domain.product_rules import (
    BOOT_SURFACE_KEYWORDS,
    compact_spaces,
    extract_price_values,
    extract_requested_price_range,
    query_requests_surface,
    requested_brand_name,
    requested_series_name,
    series_options_for_brand,
    strip_exclude_clause,
    upper_name,
)
from app.domain.seller_selection import DOMAIN_TO_SELLER

# 병렬 검색 결과를 구분하는 이름. 도메인 앞부분이라 카포스토어는 크롤러 코드(cafostore)와 달리 capostore다.
SELLER_DOMAIN_BY_KEY = {domain.split(".")[0]: domain for domain in DOMAIN_TO_SELLER}


PRODUCT_SEARCH_DROP_URL_PARTS = (
    "board",
    "event",
    "calendar",
    "dbk_event",
    "notice",
    "qna",
)
MIN_SCORE_THRESHOLD = 0.35
MAX_CANDIDATES_PER_SELLER = 5


# SERIES_PATTERNS의 각 canonical 시리즈명에 대한 큐레이션 1줄 설명. LLM이 즉석에서 생성하지 않고
# 직접 작성해둔 고정 텍스트만 사용 — 스펙/성능을 지어내는(hallucination) 위험을 없애기 위함.
SERIES_DESCRIPTIONS: dict[str, str] = {
    "머큐리얼 수퍼플라이": "나이키 최상급 스피드 라인. 초경량 니트 갑피와 저컷 디자인으로 순간 가속과 스피드에 특화된 공격수용 모델입니다.",
    "머큐리얼 베이퍼": "나이키 스피드 라인의 서브 모델. 수퍼플라이보다 안정적인 착화감과 합리적인 가격대로 스피드형 플레이를 원하는 선수에게 적합합니다.",
    "머큐리얼": "나이키의 스피드·침투 특화 축구화 라인. 가볍고 낮은 프로파일로 순간 가속에 강점이 있습니다.",
    "팬텀": "나이키의 터치·컨트롤 특화 라인. 넓은 스트라이크존과 그립 갑피로 정교한 볼 컨트롤과 패스에 강점이 있습니다.",
    "티엠포 레전드": "나이키 최상급 천연가죽 라인. 부드러운 착화감과 터치감으로 클래식한 플레이를 선호하는 미드필더에게 적합합니다.",
    "티엠포 마에스트로": "티엠포 라인의 서브 모델. 가죽 특유의 터치감을 유지하면서 합리적인 가격대의 모델입니다.",
    "티엠포": "나이키의 클래식 가죽 라인. 부드러운 착화감과 안정적인 터치를 중시하는 선수에게 적합합니다.",
    "프레데터": "아디다스의 터치·컨트롤 특화 라인. 고무 스파이크(스터드) 패턴으로 볼 그립과 슈팅 스핀에 강점이 있습니다.",
    "F50": "아디다스의 스피드 특화 라인. 초경량 설계로 가속력과 민첩성을 중시하는 공격수에게 적합합니다.",
    "코파": "아디다스의 가죽 소재 클래식 라인. 부드러운 착화감과 안정적인 터치감을 중시하는 선수에게 적합합니다.",
    "퓨쳐": "푸마의 터치·컨트롤 특화 라인. 신축성 있는 갑피로 발에 밀착되는 착화감이 특징입니다.",
    "울트라": "푸마의 스피드 특화 라인. 경량 설계와 낮은 프로파일로 가속력을 중시하는 선수에게 적합합니다.",
    "모렐리아": "미즈노의 프리미엄 가죽 라인. 얇고 부드러운 가죽으로 섬세한 터치감을 중시하는 선수에게 적합합니다.",
}


PRODUCT_SEARCH_SYSTEM_PROMPT = SystemMessage(
    content=(
        "축구화/풋살화 시리즈 추천 에이전트입니다. search_products 도구를 정확히 한 번 호출하세요. "
        "도구가 반환한 텍스트가 최종 답변으로 그대로 쓰이므로, 도구 호출 뒤에는 그 텍스트를 다시 "
        "베껴 쓰거나 요약/수정하지 말고 짧게 '완료' 한 마디만 답하세요."
    )
)


_PARALLEL_TAVILY_SEARCH = None


def _result_text(result: dict[str, Any]) -> str:
    return "\n".join(
        str(result.get(key) or "")
        for key in ("title", "content", "raw_content", "snippet")
        if result.get(key)
    )


def _candidate_text(item: dict[str, Any]) -> str:
    return compact_spaces(
        " ".join(
            str(item.get(key) or "")
            for key in ("title", "content", "raw_content", "snippet", "url")
        )
    )


def _result_domain_ok(url: str, domain: str) -> bool:
    host = urlparse(str(url or "")).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host == domain or host.endswith(f".{domain}")


def _url_has_part(url: str, parts: tuple[str, ...]) -> bool:
    lowered = str(url or "").lower()
    return any(part in lowered for part in parts)


def build_tavily_product_search_query(query: str) -> str:
    return compact_spaces(f"{query} 축구화 풋살화 시리즈 추천")


def filter_tavily_candidates(
    result_by_seller: dict[str, Any],
    *,
    min_score: float = MIN_SCORE_THRESHOLD,
    max_per_seller: int | None = MAX_CANDIDATES_PER_SELLER,
) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    counts_by_seller: dict[str, int] = {}
    for row in _flatten_parallel_tavily_result(result_by_seller):
        seller_key = str(row["seller_key"])
        if (
            max_per_seller is not None
            and counts_by_seller.get(seller_key, 0) >= max_per_seller
        ):
            continue
        keep_reason = _candidate_keep_reason(row, min_score=min_score)
        if not keep_reason:
            continue
        row["keep_reason"] = keep_reason
        kept.append(row)
        counts_by_seller[seller_key] = counts_by_seller.get(seller_key, 0) + 1
    return kept


def _flatten_parallel_tavily_result(
    result_by_seller: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for seller_key, seller_result in (result_by_seller or {}).items():
        if not isinstance(seller_result, dict) or not seller_result.get("ok"):
            continue
        seller = seller_result.get("seller") or seller_key
        domain = seller_result.get("domain") or ""
        for rank, item in enumerate(seller_result.get("results") or [], start=1):
            if not isinstance(item, dict):
                continue
            row = dict(item)
            row["seller_key"] = seller_key
            row["seller"] = seller
            row["domain"] = domain
            row["rank"] = rank
            row["score"] = float(row.get("score") or 0.0)
            row["domain_ok"] = bool(
                row.get("domain_ok", _result_domain_ok(row.get("url", ""), domain))
            )
            row["price_candidates"] = extract_price_values(_candidate_text(row))
            row["dropped_url"] = _url_has_part(
                row.get("url", ""), PRODUCT_SEARCH_DROP_URL_PARTS
            )
            rows.append(row)
    return rows


def _candidate_keep_reason(row: dict[str, Any], *, min_score: float) -> str | None:
    if not row.get("domain_ok"):
        return None
    if row.get("dropped_url"):
        return None
    if row.get("score", 0.0) < min_score:
        return None
    return "score_threshold"


def _requested_price_label(query: str) -> str | None:
    normalized = str(query or "").replace(",", "")
    if match := re.search(r"(\d+)\s*만원\s*(대|이하|이상)?", normalized):
        return f"{match.group(1)}만원{match.group(2) or ''}"
    if match := re.search(r"(\d{5,7})\s*원\s*(대|이하|이상)?", normalized):
        return f"{int(match.group(1)):,}원{match.group(2) or ''}"
    return None


def build_recommendation_reason(row: dict[str, Any], query: str) -> str:
    series = row.get("series_name")
    description = SERIES_DESCRIPTIONS.get(series or "")

    parts: list[str] = []
    brand = row.get("brand")
    if brand:
        parts.append(f"{brand} 조건에 맞습니다")

    price_label = _requested_price_label(query)
    if price_label and row.get("sale_price") is not None:
        parts.append(f"{price_label} 예산대에 들어옵니다")

    requested_surfaces = [
        surface for surface in BOOT_SURFACE_KEYWORDS if surface in upper_name(query)
    ]
    surface = row.get("surface")
    if surface and requested_surfaces:
        parts.append(f"{surface} 지면 조건과 일치합니다")
    elif surface:
        parts.append(f"{surface} 지면용 후보입니다")

    if not parts and not description:
        return "상품명과 판매가가 확인된 축구화/풋살화 후보입니다."

    match_summary = (", ".join(parts) + ".") if parts else ""
    return f"{description} {match_summary}".strip()


_NO_RESULT_ANSWER_PREFIXES = (
    # 주의: 성공 응답(format_product_search_results 하단)도 "지원 판매처 4곳의 Tavily 검색
    # 결과에서"로 시작하므로, 여기서는 "찾지 못했습니다"까지 포함한 전체 문장을 접두어로 써서
    # 두 메시지가 서로 다른 접두어를 갖도록 한다(짧은 공통 substring으로 두면 성공 응답까지
    # "결과 없음"으로 오판되어 카드가 전혀 파싱되지 않는다).
    "지원 판매처 4곳의 Tavily 검색 결과에서 요청 조건에 맞는 축구화/풋살화 시리즈 후보를 찾지 못했습니다",
    "지원 판매처 검색에서는 요청 조건에 맞는 실제 판매 상품을 찾지 못했습니다",
    "상품 검색 중 외부 검색 서비스를 사용할 수 없어 실제 상품을 확인하지 못했습니다",
)


def is_no_result_answer(text: str) -> bool:
    """조건에 맞는 실제 상품을 찾지 못했을 때의 안내 텍스트인지 판별한다.

    이름은 기존 호출부 호환을 위해 유지하지만 외부 검색 오류 안내도 포함한다. 이런 텍스트는
    실제 상품 데이터(가격/URL)가 없는 일반 안내 문구일 뿐이므로,
    LLM 카드 추출기로 넘겨 '추천 상품 카드'로 오인 파싱되지 않도록 막는 데 사용한다.
    """
    stripped = str(text or "").strip()
    return any(stripped.startswith(prefix) for prefix in _NO_RESULT_ANSWER_PREFIXES)


def build_product_search_error_answer() -> str:
    return (
        "상품 검색 중 외부 검색 서비스를 사용할 수 없어 실제 상품을 확인하지 못했습니다.\n\n"
        "검증되지 않은 상품이나 가격은 대신 생성하지 않았습니다. 잠시 후 다시 검색해 주세요."
    )


def build_product_search_fallback_answer(
    query: str,
    rejection_summary: dict[str, int] | None = None,
) -> str:
    lines = [
        "지원 판매처 검색에서는 요청 조건에 맞는 실제 판매 상품을 찾지 못했습니다.",
        "",
        "대신 일반적인 시리즈 기준으로 보면 아래 방향으로 다시 찾아보는 것이 좋습니다.",
        "",
        "- 스피드/침투 성향: 나이키 머큐리얼, 아디다스 F50 계열",
        "- 터치/컨트롤 성향: 나이키 팬텀, 아디다스 프레데터 계열",
        "- 안정감/착화감 성향: 나이키 티엠포, 아디다스 코파 계열",
        "",
        "정확한 판매가, 재고, 구매 가능 여부는 판매처 검색 결과가 없어서 확인하지 못했습니다.",
        "FG, AG, TF, IC 중 실제로 신을 지면을 좁히면 다시 검색 정확도가 올라갑니다.",
    ]
    if rejection_summary:
        summary = ", ".join(
            f"{reason}={count}" for reason, count in sorted(rejection_summary.items())
        )
        lines.append("")
        lines.append(f"필터 탈락 요약: {summary}")
    return "\n".join(lines)


_URL_SAFE = "%:/?#[]@!$&'*+,;=~"


def format_product_search_results(
    rows: list[dict[str, Any]],
    query: str,
    rejection_summary: dict[str, int] | None = None,
) -> str:
    if not rows:
        message = (
            "지원 판매처 4곳의 Tavily 검색 결과에서 요청 조건에 맞는 축구화/풋살화 시리즈 후보를 찾지 못했습니다.\n\n"
            "현재 필터는 score 0.35 이상, 게시판/이벤트 URL 제외, 상품명/판매가 라벨 확인, "
            "브랜드/가격대/지면 조건 일치를 기준으로 적용됩니다."
        )
        if rejection_summary:
            summary = ", ".join(
                f"{reason}={count}"
                for reason, count in sorted(rejection_summary.items())
            )
            message += f"\n\n필터 탈락 요약: {summary}"
        return message

    lines = [
        "지원 판매처 4곳의 Tavily 검색 결과에서 조건에 맞는 축구화/풋살화 시리즈 후보입니다.",
        "",
    ]
    for idx, row in enumerate(rows, start=1):
        reason = build_recommendation_reason(row, query)
        series = row.get("series_name") or ""
        # 줄 끝 공백 2칸은 CommonMark hard line break — 채팅 UI가 markdown으로 렌더링할 때
        # 한 문단으로 뭉치지 않고 항목별로 줄바꿈되게 한다.
        lines.append(f"{idx}. {series}  ")
        if url := row.get("product_url"):
            lines.append(f"추천 이유: {reason}  ")
            # 괄호·공백이 있으면 markdown 링크가 중간에 끊긴다
            lines.append(f"[판매처에서 보기]({quote(url, safe=_URL_SAFE)})")
        else:
            lines.append(f"추천 이유: {reason}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _raw_cache_search_keyword(query: str) -> str | None:
    """Seller Search가 이미 사용 중인 raw_items_cache는 시리즈명 단위로 색인되어 있으므로,
    쿼리에서 인식 가능한 시리즈가 없으면 캐시 조회 자체를 건너뛴다."""
    return requested_series_name(strip_exclude_clause(query))


def _raw_cache_search_keywords(query: str) -> list[str]:
    """캐시 조회에 쓸 키워드 목록을 반환한다.

    쿼리에 특정 시리즈명이 있으면 그 하나만 쓰고, 시리즈 없이 브랜드만 있으면(예: "나이키
    10만원대 TF 추천해줘") 그 브랜드의 큐레이션 시리즈 전체를 조회해 병합한다 — 안 그러면
    캐시에 이미 데이터가 있어도 사용자가 시리즈까지 안 골랐다는 이유만으로 매번 라이브 Tavily
    검색에 노출되어 같은 조건인데도 결과가 호출마다 들쭉날쭉해졌다(실사용 재현으로 확인).
    """
    stripped = strip_exclude_clause(query)
    keyword = _raw_cache_search_keyword(stripped)
    if keyword:
        return [keyword]
    return series_options_for_brand(requested_brand_name(stripped))


def _raw_cache_search_items(query: str) -> list[dict[str, Any]]:
    keywords = _raw_cache_search_keywords(query)
    if not keywords:
        return []
    min_price, max_price = extract_requested_price_range(query) or (0, 9_999_999)

    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for keyword in keywords:
        for cache_item in load_raw_items_cache(keyword, min_price, max_price) or []:
            if not isinstance(cache_item, dict):
                continue
            raw_name = cache_item.get("product_name") or ""
            if not raw_name:
                continue
            dedupe_key = (raw_name, cache_item.get("product_url") or "")
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            items.append(
                {
                    "input_index": None,
                    "seller": cache_item.get("seller") or "",
                    "seller_key": cache_item.get("seller") or "",
                    "source_url": cache_item.get("product_url") or "",
                    "source_title": raw_name,
                    "source_rank": None,
                    "search_score": 0.9,
                    "local_index": len(items) + 1,
                    "raw_name": raw_name,
                    "brand": None,
                    "consumer_price": None,
                    "sale_price": cache_item.get("product_price"),
                    "price_source": "raw_items_cache",
                    "evidence_text": raw_name,
                }
            )
    return items


def build_product_search_pipeline_result(
    query: str,
    parallel_result: dict[str, Any],
    extra_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    filtered_candidates = filter_tavily_candidates(parallel_result)
    product_items = extract_product_items(filtered_candidates)
    if extra_items:
        product_items = product_items + extra_items
    normalized_products, rejected_products, rejection_summary = (
        collect_product_filter_diagnostics(product_items, query)
    )
    deduped_series = dedupe_extracted_series(normalized_products)
    answer = format_product_search_results(deduped_series, query, rejection_summary)
    return {
        "query": query,
        "filtered_candidates": filtered_candidates,
        "product_items": product_items,
        "normalized_products": normalized_products,
        "rejected_products": rejected_products,
        "rejection_summary": rejection_summary,
        "deduped_series": deduped_series,
        "answer": answer,
    }


# format_product_search_results()가 만드는 "N. 시리즈명" 헤더 + 들여쓴 "라벨: 값" 줄 포맷을
# 그대로 되짚는 파서. 표가 아니라 프로즈 스트리밍 텍스트로 바뀌어도 카드 데이터(품명/가격/
# 추천 이유/링크)는 여전히 결정적으로(=LLM 호출 없이) 추출한다.
_PRODUCT_HEADER_RE = re.compile(r"^\s*\d+\.\s*(?P<name>.+?)\s*$")
_PRODUCT_LINK_RE = re.compile(r"^\s*\[판매처에서 보기\]\((\S+)\)\s*$")
_PRODUCT_REASON_RE = re.compile(r"^\s*추천 이유\s*:\s*(.*)$")


def parse_product_markdown_table(text: str) -> list[dict[str, Any]]:
    parsed: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in str(text or "").splitlines():
        if reason_match := _PRODUCT_REASON_RE.match(line):
            if current is not None:
                current["recommendation"] = reason_match.group(1).strip()
            continue
        if link_match := _PRODUCT_LINK_RE.match(line):
            if current is not None:
                current["url"] = link_match.group(1)
            continue
        if header_match := _PRODUCT_HEADER_RE.match(line):
            name = header_match.group("name").strip()
            if not name:
                continue
            if current:
                parsed.append(current)
            current = {
                "name": name,
                "features": "",
                "recommendation": "",
                "price": "",
                "url": None,
            }
    if current:
        parsed.append(current)
    return parsed


def _build_profile_context(user_profile: dict[str, Any] | None) -> str:
    profile = user_profile or {}
    fields: list[str] = []
    labels = {
        "brand": "선호 브랜드",
        "budget": "예산",
        "surface": "지면",
        "position": "포지션",
        "age_group": "연령대",
        "play_style": "플레이 스타일",
        "physical_traits": "신체 특징",
    }
    for key, label in labels.items():
        value = profile.get(key)
        if value:
            if isinstance(value, list):
                value = ", ".join(str(item) for item in value)
            fields.append(f"- {label}: {value}")
    return "\n".join(fields)


def _create_tavily_tool(domain: str):
    from langchain_community.tools.tavily_search import TavilySearchResults

    return TavilySearchResults(
        max_results=5,
        include_answer=False,
        include_raw_content=False,
        include_images=False,
        format_output=True,
        search_depth="advanced",
        include_domains=[domain],
        exclude_domains=["ads.com", "spam.com"],
    )


def _seller_branch(tool, seller: str, domain: str):
    from langchain_core.runnables import RunnableLambda

    async def _run(payload: dict[str, Any]):
        query = payload.get("query", "") if isinstance(payload, dict) else str(payload)
        started = time.perf_counter()
        try:
            raw_results = await tool.ainvoke({"query": query})
            results = raw_results if isinstance(raw_results, list) else []
            for item in results:
                if isinstance(item, dict):
                    item["domain_ok"] = _result_domain_ok(item.get("url", ""), domain)
            return {
                "seller": seller,
                "domain": domain,
                "ok": True,
                "elapsed_sec": round(time.perf_counter() - started, 3),
                "results": results,
                "error": None,
            }
        except Exception as exc:
            return {
                "seller": seller,
                "domain": domain,
                "ok": False,
                "elapsed_sec": round(time.perf_counter() - started, 3),
                "results": [],
                "error": repr(exc),
            }

    return RunnableLambda(_run)


def get_parallel_tavily_search():
    global _PARALLEL_TAVILY_SEARCH
    if _PARALLEL_TAVILY_SEARCH is None:
        from langchain_core.runnables import RunnableParallel

        branches = {}
        for seller_key, domain in SELLER_DOMAIN_BY_KEY.items():
            branches[seller_key] = _seller_branch(
                _create_tavily_tool(domain),
                DOMAIN_TO_SELLER[domain],
                domain,
            )
        _PARALLEL_TAVILY_SEARCH = RunnableParallel(branches)
    return _PARALLEL_TAVILY_SEARCH


async def run_parallel_tavily_product_search(query: str) -> dict[str, Any]:
    tavily_query = build_tavily_product_search_query(query)
    return await get_parallel_tavily_search().ainvoke(
        {"query": tavily_query},
        config={"max_concurrency": len(SELLER_DOMAIN_BY_KEY)},
    )


def _merge_parallel_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for result in results:
        for key, seller_result in (result or {}).items():
            if not isinstance(seller_result, dict):
                continue
            target = merged.setdefault(
                key,
                {
                    "seller": seller_result.get("seller"),
                    "domain": seller_result.get("domain"),
                    "ok": bool(seller_result.get("ok")),
                    "elapsed_sec": seller_result.get("elapsed_sec"),
                    "results": [],
                    "error": seller_result.get("error"),
                },
            )
            target["ok"] = bool(target.get("ok") or seller_result.get("ok"))
            target["results"].extend(seller_result.get("results") or [])
    return merged


def _parallel_search_state(parallel_result: dict[str, Any]) -> tuple[str, list[str]]:
    branches = [
        value for value in (parallel_result or {}).values() if isinstance(value, dict)
    ]
    failed_sellers = [
        str(branch.get("seller") or branch.get("domain") or "지원 판매처")
        for branch in branches
        if not branch.get("ok")
    ]
    if branches and not any(branch.get("ok") for branch in branches):
        return "error", failed_sellers
    return "available", failed_sellers


def _set_pipeline_status(
    result: dict[str, Any],
    *,
    source: str,
    status: str,
    failed_sellers: list[str] | None = None,
) -> dict[str, Any]:
    result["source"] = source
    result["search_status"] = status
    result["failed_sellers"] = list(dict.fromkeys(failed_sellers or []))
    return result


async def _run_surface_expanded_search(query: str) -> dict[str, Any]:
    expansion_queries = [f"{query} {surface}" for surface in ("FG", "AG", "TF", "IC")]
    expanded_results = await asyncio.gather(
        *(
            run_parallel_tavily_product_search(expanded_query)
            for expanded_query in expansion_queries
        )
    )
    return _merge_parallel_results(expanded_results)


async def run_product_search_pipeline(query: str) -> dict[str, Any]:
    # seller_search_agent.search_sellers와 동일한 순서: raw_items_cache에 매칭되는 항목이 있으면
    # 그걸로 결정적으로 답을 만들고, 없을 때만 실시간 Tavily 검색으로 폴백한다. 예전엔 캐시 유무와
    # 무관하게 매번 Tavily를 먼저 돌리고 캐시는 그저 덧붙이기만 해서, 매 턴 라이브 검색 결과 편차에
    # 그대로 노출돼 같은 조건인데도 "됐다가 안됐다가"하는 문제가 있었다.
    cache_items = await asyncio.to_thread(_raw_cache_search_items, query)
    if cache_items:
        result = build_product_search_pipeline_result(
            query, {}, extra_items=cache_items
        )
        result["parallel_result"] = {}
        result["expanded_search"] = False
        if not result["deduped_series"]:
            result["answer"] = build_product_search_fallback_answer(
                query, result.get("rejection_summary")
            )
        result["initial_parallel_result"] = {}
        return _set_pipeline_status(
            result,
            source="raw_cache",
            status="ok" if result["deduped_series"] else "no_results",
        )

    try:
        parallel_result = await run_parallel_tavily_product_search(query)
    except Exception:
        result = build_product_search_pipeline_result(query, {})
        result["parallel_result"] = {}
        result["initial_parallel_result"] = {}
        result["expanded_search"] = False
        result["answer"] = build_product_search_error_answer()
        return _set_pipeline_status(result, source="web_search", status="error")

    initial_state, initial_failed_sellers = _parallel_search_state(parallel_result)
    result = build_product_search_pipeline_result(query, parallel_result)
    result["parallel_result"] = parallel_result
    result["expanded_search"] = False

    failed_sellers = initial_failed_sellers
    if (
        initial_state != "error"
        and not result["deduped_series"]
        and not query_requests_surface(query)
    ):
        try:
            expanded_parallel_result = await _run_surface_expanded_search(query)
        except Exception:
            expanded_parallel_result = {}
        expanded_state, expanded_failed_sellers = _parallel_search_state(
            expanded_parallel_result
        )
        failed_sellers.extend(expanded_failed_sellers)
        if expanded_state != "error":
            expanded_result = build_product_search_pipeline_result(
                query, expanded_parallel_result
            )
            expanded_result["parallel_result"] = expanded_parallel_result
            expanded_result["expanded_search"] = True
            result = expanded_result

    if not result["deduped_series"]:
        if initial_state == "error":
            result["answer"] = build_product_search_error_answer()
        else:
            result["answer"] = build_product_search_fallback_answer(
                query, result.get("rejection_summary")
            )

    result["initial_parallel_result"] = parallel_result
    return _set_pipeline_status(
        result,
        source="web_search",
        status=(
            "ok"
            if result["deduped_series"]
            else "error"
            if initial_state == "error"
            else "no_results"
        ),
        failed_sellers=failed_sellers,
    )


async def run_product_search(query: str) -> str:
    return (await run_product_search_pipeline(query))["answer"]


@tool
async def search_products(query: str) -> str:
    """조건에 맞는 축구화/풋살화 시리즈 후보를 검색해 번호 목록 텍스트(표 아님)로 반환합니다."""
    return await run_product_search(query)


_PRODUCT_SEARCH_REACT_AGENT = None


def _get_product_search_react_agent():
    global _PRODUCT_SEARCH_REACT_AGENT
    if _PRODUCT_SEARCH_REACT_AGENT is None:
        from langchain_openai import ChatOpenAI
        from langgraph.prebuilt import create_react_agent

        _PRODUCT_SEARCH_REACT_AGENT = create_react_agent(
            ChatOpenAI(model="gpt-4o-mini", temperature=0),
            tools=[search_products],
            prompt=PRODUCT_SEARCH_SYSTEM_PROMPT,
        )
    return _PRODUCT_SEARCH_REACT_AGENT


async def product_search_agent(
    query: str, user_profile: dict | None = None, config=None
) -> str:
    profile_context = _build_profile_context(user_profile)
    final_query = query
    if profile_context:
        final_query = f"{query}\n\n[사용자 프로필]\n{profile_context}"
    # config(콜백 포함)를 넘겨야 상위 그래프의 astream_events가 이 react agent 내부 LLM의
    # 토큰 스트림까지 이벤트로 잡아낼 수 있다 — 안 넘기면 답변이 스트리밍 없이 한 번에 나온다.
    result = await _get_product_search_react_agent().ainvoke(
        {"messages": [HumanMessage(content=final_query)]}, config=config
    )
    # LLM에게 도구 결과를 "그대로 베껴 출력"하라고 시키면 gpt-4o-mini 같은 소형 모델이 실사용에서
    # 반복적으로 같은 텍스트를 한 번 더 생성해버리는 문제가 확인됐다(원시 SSE 캡처로 검증 —
    # AIMessage.content 자체에 텍스트가 두 번 들어있었음, _run_search 재실행과는 무관). 모델이
    # 생성한 최종 메시지를 신뢰하지 않고 search_products 도구가 반환한 원문(ToolMessage)을 직접
    # 사용해 이 반복 생성 문제를 근본적으로 없앤다.
    for message in reversed(result["messages"]):
        if isinstance(message, ToolMessage):
            return str(message.content)
    return result["messages"][-1].content
