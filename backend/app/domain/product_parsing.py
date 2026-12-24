"""검색 결과 텍스트를 상품 항목으로 읽고, 요청 조건에 맞는 상품만 남긴다."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from app.domain.product_rules import (
    SERIES_BRAND,
    coerce_verified_price,
    compact_spaces,
    detect_brand,
    excluded_series_names,
    extract_category,
    extract_requested_price_range,
    extract_series_name,
    extract_surface,
    is_boot_product,
    parse_krw_price,
    requested_brand_aliases,
    requested_series_name,
    strip_exclude_clause,
    surface_matches_query,
)
from app.domain.seller_selection import DOMAIN_TO_SELLER

MAX_PRODUCT_ITEMS = 80


PRODUCT_FIELD_LABELS = {
    "name": "상품명",
    "maker": "제조사",
    "consumer_price": "소비자가",
    "sale_price": "판매가",
    "won": "원",
}


def _excerpt(value: Any, limit: int = 180) -> str:
    text = compact_spaces(value)
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _seller_domain(url: str) -> str | None:
    host = urlparse(str(url or "")).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    for domain in DOMAIN_TO_SELLER:
        if host == domain or host.endswith(f".{domain}"):
            return domain
    return None


def _clean_product_field(value: str) -> str:
    text = compact_spaces(value)
    text = re.sub(r"^[+:\-\]\[]+", "", text).strip()
    text = re.sub(r"[+:\-\]\[]+$", "", text).strip()
    return text


def _extract_labeled_value(
    block: str, label: str, stop_labels: list[str]
) -> str | None:
    stop_pattern = "|".join(re.escape(stop) for stop in stop_labels if stop != label)
    pattern = rf"{re.escape(label)}\s*[:]\s*(.*?)(?=(?:\s*[+|]\s*)?(?:{stop_pattern})\s*[:]|$)"
    match = re.search(pattern, block)
    if not match:
        return None
    value = _clean_product_field(match.group(1))
    return value or None


def _extract_product_blocks(text: str) -> list[str]:
    name_label = PRODUCT_FIELD_LABELS["name"]
    normalized = compact_spaces(text)
    if name_label not in normalized:
        return []
    chunks = re.split(rf"(?={re.escape(name_label)}\s*[:])", normalized)
    return [chunk for chunk in chunks if chunk.startswith(name_label)]


def _matches_requested_brand(brand: str | None, raw_name: str, query: str) -> bool:
    aliases = requested_brand_aliases(query)
    if not aliases:
        return True
    text = f"{brand or ''} {raw_name or ''}".lower()
    return any(alias.lower() in text for alias in aliases)


def _matches_requested_series(
    series_name: str | None, raw_name: str, query: str
) -> bool:
    requested = requested_series_name(query)
    if not requested:
        return True
    candidate = series_name or extract_series_name(raw_name)
    if not candidate:
        return False
    return candidate.startswith(requested)


def _price_match_for_item(
    item: dict[str, Any], query: str
) -> tuple[bool, str | None, int | None]:
    price_range = extract_requested_price_range(query)
    sale_price = coerce_verified_price(item.get("sale_price"))
    if sale_price is not None:
        matches = not price_range or price_range[0] <= sale_price <= price_range[1]
        return matches, "sale_price", sale_price

    consumer_price = coerce_verified_price(item.get("consumer_price"))
    if consumer_price is not None:
        matches = not price_range or price_range[0] <= consumer_price <= price_range[1]
        return matches, "consumer_price", consumer_price

    return False, None, None


def _build_product_item(
    candidate: dict[str, Any], block: str, local_index: int
) -> dict[str, Any] | None:
    labels = list(PRODUCT_FIELD_LABELS.values())
    raw_name = _extract_labeled_value(block, PRODUCT_FIELD_LABELS["name"], labels)
    if not raw_name:
        return None

    brand = _extract_labeled_value(block, PRODUCT_FIELD_LABELS["maker"], labels)
    consumer_price_text = _extract_labeled_value(
        block, PRODUCT_FIELD_LABELS["consumer_price"], labels
    )
    sale_price_text = _extract_labeled_value(
        block, PRODUCT_FIELD_LABELS["sale_price"], labels
    )
    consumer_price = parse_krw_price(consumer_price_text or "")
    sale_price = parse_krw_price(sale_price_text or "")

    return {
        "input_index": None,
        "seller": candidate.get("seller") or "",
        "seller_key": candidate.get("seller_key") or "",
        "source_url": candidate.get("url") or "",
        "source_title": candidate.get("title") or "",
        "source_rank": candidate.get("rank"),
        "search_score": round(float(candidate.get("score") or 0.0), 4),
        "local_index": local_index,
        "raw_name": raw_name,
        "brand": brand,
        "consumer_price": consumer_price,
        "sale_price": sale_price,
        "price_source": "sale_price_label" if sale_price is not None else None,
        "evidence_text": _excerpt(block, 320),
    }


def extract_product_items_from_candidate(
    candidate: dict[str, Any], max_items: int = 12
) -> list[dict[str, Any]]:
    text = candidate.get("content") or candidate.get("raw_content") or ""
    items: list[dict[str, Any]] = []
    for local_index, block in enumerate(_extract_product_blocks(text), start=1):
        item = _build_product_item(candidate, block, local_index)
        if item is None:
            continue
        items.append(item)
        if len(items) >= max_items:
            break
    return items


def extract_product_items(
    candidates: list[dict[str, Any]], max_items: int = MAX_PRODUCT_ITEMS
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None, str]] = set()
    for candidate in candidates:
        for item in extract_product_items_from_candidate(candidate):
            key = (
                item.get("raw_name") or "",
                item.get("sale_price"),
                item.get("source_url") or "",
            )
            if key in seen:
                continue
            seen.add(key)
            item["input_index"] = len(items) + 1
            items.append(item)
            if len(items) >= max_items:
                return items
    return items


def normalize_product_item(item: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    if not is_boot_product(item):
        return None
    raw_name = item.get("raw_name") or ""
    surface = extract_surface(raw_name)
    series_name = extract_series_name(raw_name)
    if not series_name:
        return None
    brand = detect_brand(item) or SERIES_BRAND.get(series_name)
    normalized = dict(item)
    normalized.update(
        {
            "brand": brand,
            "series_name": series_name,
            "surface": surface,
            "category": extract_category(raw_name, surface),
            "product_url": item.get("source_url") or item.get("url"),
            "sale_price": coerce_verified_price(item.get("sale_price")),
            "consumer_price": coerce_verified_price(item.get("consumer_price")),
        }
    )
    return normalized


def classify_product_item(
    item: dict[str, Any], query: str | None = None
) -> tuple[dict[str, Any] | None, str | None]:
    # exclude 절을 벗겨내지 않으면 거절된 시리즈명이 뒤이은 substring 매칭(requested_series_name)에
    # "요청된 시리즈"로 오인식돼(예: "10만원대 exclude: 머큐리얼 베이퍼"에서 "머큐리얼"이 매칭됨),
    # 그 시리즈만 통과시키고 다른 시리즈는 전부 걸러버리는 문제가 있었다(retry 시 "다른 거 없어?"가
    # 오히려 같은/제외된 시리즈만 다시 보여주던 실사용 버그의 원인).
    excluded = excluded_series_names(query or "")
    query = strip_exclude_clause(query or "")
    if not isinstance(item, dict):
        return None, "invalid_item"
    normalized = normalize_product_item(item)
    if normalized is None:
        return None, "not_boot_or_missing_series"
    if not normalized.get("product_url"):
        return normalized, "missing_url"
    if _seller_domain(normalized["product_url"]) is None:
        return normalized, "unsupported_seller"
    if normalized.get("series_name") in excluded:
        return normalized, "excluded_series"
    if not _matches_requested_brand(
        normalized.get("brand"), normalized.get("raw_name", ""), query
    ):
        return normalized, "brand_mismatch"
    if not _matches_requested_series(
        normalized.get("series_name"), normalized.get("raw_name", ""), query
    ):
        return normalized, "series_mismatch"

    price_ok, price_source, price_value = _price_match_for_item(normalized, query)
    if price_source is None:
        return normalized, "unverified_price"
    if not price_ok:
        return normalized, "price_mismatch"
    if price_source:
        normalized["price_match_source"] = price_source
        normalized["price_match_value"] = price_value

    if not surface_matches_query(normalized.get("surface"), query):
        return normalized, "surface_mismatch"
    if price_value is not None and price_value < 20000:
        return normalized, "invalid_low_sale_price"
    return normalized, None


def collect_product_filter_diagnostics(
    items: list[dict[str, Any]],
    query: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    summary: dict[str, int] = {}
    for item in items:
        normalized, reject_reason = classify_product_item(item, query)
        if reject_reason is None and normalized is not None:
            accepted.append(normalized)
            continue

        reason = reject_reason or "unknown"
        rejected_source = normalized if isinstance(normalized, dict) else item
        rejected_item = (
            dict(rejected_source)
            if isinstance(rejected_source, dict)
            else {"input_type": type(item).__name__}
        )
        rejected_item["reject_reason"] = reason
        rejected.append(rejected_item)
        summary[reason] = summary.get(reason, 0) + 1
    return accepted, rejected, summary


def filter_normalized_products(
    items: list[dict[str, Any]], query: str | None = None
) -> list[dict[str, Any]]:
    accepted, _, _ = collect_product_filter_diagnostics(items, query)
    return accepted


def _product_dedupe_key(row: dict[str, Any]) -> tuple[Any, ...]:
    # 가격/판매처는 dedup 키에서 뺀다 — "시리즈 추천"은 SKU/판매처 단위가 아니라 시리즈+지면
    # 단위여야 하므로, 같은 시리즈가 가격만 다른 여러 행으로 쪼개지지 않게 한다.
    return (
        row.get("brand") or "",
        row.get("series_name") or "",
        row.get("surface") or "",
    )


def _is_cheaper_candidate(row: dict[str, Any], previous: dict[str, Any]) -> bool:
    """같은 시리즈+지면 중 더 저렴한 쪽(최저가 1개만 표시)을 남긴다. 가격이 같으면 검색 점수로 판단."""
    row_price = coerce_verified_price(row.get("sale_price")) or coerce_verified_price(
        row.get("consumer_price")
    )
    prev_price = coerce_verified_price(
        previous.get("sale_price")
    ) or coerce_verified_price(previous.get("consumer_price"))
    if (row_price is None) != (prev_price is None):
        return prev_price is None
    if row_price is not None and prev_price is not None and row_price != prev_price:
        return row_price < prev_price
    return float(row.get("search_score") or 0.0) > float(
        previous.get("search_score") or 0.0
    )


def dedupe_extracted_series(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best_by_key: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in rows:
        key = _product_dedupe_key(row)
        previous = best_by_key.get(key)
        if previous is None or _is_cheaper_candidate(row, previous):
            best_by_key[key] = row
    return sorted(
        best_by_key.values(),
        key=lambda row: (
            row.get("sale_price") is None,
            row.get("sale_price") or 9_999_999,
            -(float(row.get("search_score") or 0.0)),
        ),
    )
