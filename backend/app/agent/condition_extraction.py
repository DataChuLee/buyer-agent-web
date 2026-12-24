"""사용자 메시지에서 의도와 상품 조건을 뽑는다. 메인 그래프와 워커가 함께 쓴다."""

from __future__ import annotations

import re
from typing import Literal, cast

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.agent.state import BuyerAgentStateV2, last_user_message
from app.domain.condition_sanitization import normalize_profile, sanitize_condition_map
from app.domain.product_rules import (
    BOOT_SURFACE_KEYWORDS,
    BRAND_RULES,
    requested_series_name,
)
from app.domain.seller_normalization import find_seller_crawlers_in_query

load_dotenv()

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

_CAPABILITY_PRIORITY = ("product_search", "seller_search", "product_analysis")


class ExtractedConditions(BaseModel):
    brand: str | None = Field(None)
    budget: str | None = Field(None)
    surface: str | None = Field(None)
    position: str | None = Field(None)
    age_group: str | None = Field(None)
    product_name: str | None = Field(None)
    seller: str | None = Field(None)
    size: str | None = Field(None)


ShoppingCapability = Literal["product_search", "seller_search", "product_analysis"]


class ExtractionResult(BaseModel):
    intent: Literal["shopping", "product_guide", "chitchat"]
    requested_capabilities: list[ShoppingCapability] = Field(default_factory=list)
    conditions: ExtractedConditions


def _looks_like_purchase_intent(message: str) -> bool:
    patterns = [
        r"이걸로\s*살게",
        r"이거로\s*살게",
        r"구매해줘",
        r"주문해줘",
        r"결제\s*직전",
        r"주문\s*진행",
        r"살게",
    ]
    return any(re.search(pattern, message) for pattern in patterns)


def _should_continue_purchase(state: BuyerAgentStateV2, message: str) -> bool:
    return state.get("purchase_status") in {
        "awaiting_product_selection",
        "awaiting_purchase_info",
    }


_PRODUCT_SEARCH_RESET_KEYS = {"brand", "budget", "surface", "product_name", "seller"}


def extract_explicit_product_conditions(message: str) -> dict[str, str]:
    """최신 사용자 발화에 명시된 상품 검색 조건만 규칙 기반으로 추출한다."""
    raw = str(message or "")
    lowered = raw.lower()
    upper = raw.upper().replace("AG PRO", "AG-PRO")
    conditions: dict[str, str] = {}

    for brand, aliases in BRAND_RULES.items():
        if any(alias.lower() in lowered for alias in aliases):
            conditions["brand"] = brand
            break

    if match := re.search(r"(\d+)\s*만원\s*(대|이하|이상)?", raw):
        suffix = match.group(2) or ""
        conditions["budget"] = f"{match.group(1)}만원{suffix}"
    elif match := re.search(r"(\d{5,7})\s*원\s*(대|이하|이상)?", raw.replace(",", "")):
        suffix = match.group(2) or ""
        conditions["budget"] = f"{match.group(1)}원{suffix}"

    for surface in BOOT_SURFACE_KEYWORDS:
        normalized = surface.replace("AG PRO", "AG-PRO")
        if re.search(rf"(?<![A-Z0-9]){re.escape(normalized)}(?![A-Z0-9])", upper):
            conditions["surface"] = normalized
            break

    if series := requested_series_name(raw):
        conditions["product_name"] = series

    if match := re.search(r"사이즈\s*(?:가|는|이)?\s*(\d{3})|(\d{3})\s*사이즈", raw):
        conditions["size"] = match.group(1) or match.group(2)

    return conditions


def _is_fresh_product_search_request(
    message: str, explicit_conditions: dict[str, str]
) -> bool:
    """브랜드/예산을 명시한 새 추천 요청이면 이전 필터 조건을 재사용하지 않는다."""
    text = str(message or "").lower()
    has_core_condition = bool(
        explicit_conditions.get("brand") or explicit_conditions.get("budget")
    )
    has_search_phrase = any(
        token in text for token in ("추천", "축구화", "풋살화", "찾아", "골라")
    )
    return has_core_condition and has_search_phrase


def merge_product_conditions(
    existing_conditions: dict,
    extracted_conditions: dict,
    explicit_conditions: dict[str, str],
    latest_message: str,
) -> dict:
    existing = sanitize_condition_map(existing_conditions or {})
    extracted_conditions = dict(extracted_conditions or {})
    # LLM 조건 추출기는 "TF"처럼 짧고 모호한 답변을 surface로 못 잡고 product_name으로
    # 잘못 채우는 경우가 실측으로 확인됐다(예: "TF" 단독 답변 -> {"product_name": "TF"}).
    # product_name은 큐레이션된 시리즈 선택 여부를 판단하는 필드이므로, 인식 가능한 시리즈명이
    # 아니면 신뢰하지 않는다(그대로 두면 check_conditions의 시리즈 재질문이 조용히 스킵됨).
    if extracted_conditions.get("product_name") and not requested_series_name(
        extracted_conditions["product_name"]
    ):
        extracted_conditions.pop("product_name", None)
    new_conditions = sanitize_condition_map(
        {**extracted_conditions, **explicit_conditions}
    )

    if _is_fresh_product_search_request(latest_message, explicit_conditions):
        base_conditions = {
            key: value
            for key, value in existing.items()
            if key not in _PRODUCT_SEARCH_RESET_KEYS
        }
        if "surface" not in explicit_conditions:
            new_conditions.pop("surface", None)
    else:
        base_conditions = existing

    return sanitize_condition_map({**base_conditions, **new_conditions})


_SELLER_REQUEST_RE = re.compile(
    r"판매|파는|(?:구매|구입)\s*(?:가능|링크)|사는\s*(?:곳|데|법)|팔[아고]|구매처|구입처|매장|쇼핑몰|사이트|스토어|어디|어느|재고"
    r"|최저가|(?:제일|가장)\s*(?:싼|싸|저렴)|(?:사|살|구매할|구입할)\s*(?:수|곳|데)"
)


def _asks_for_seller(message: str) -> bool:
    """판매처를 묻는 말이 있는지. LLM이 상품 추천 요청에 판매처 검색을 덧붙이는 오류를 거르는 데 쓴다."""
    return bool(
        _SELLER_REQUEST_RE.search(message) or find_seller_crawlers_in_query(message)
    )


async def extract_condition_values(message: str) -> dict:
    """의도는 다시 분류하지 않고, 답변에 담긴 조건 값만 LLM으로 뽑는다."""
    extractor = llm.with_structured_output(ExtractionResult)
    cond_result = cast(
        ExtractionResult,
        await extractor.ainvoke(
            [
                SystemMessage(
                    content="Extract only the product condition values from the user's reply. Do not infer intent."
                ),
                HumanMessage(content=message),
            ]
        ),
    )
    return cond_result.conditions.model_dump()


async def extract_conditions_and_intent(state: BuyerAgentStateV2) -> dict:
    previous_intent = state.get("intent", "")
    user_profile = normalize_profile(dict(state.get("user_profile") or {}))
    structured_items = [
        f"{k}: {user_profile[k]}" for k in user_profile if user_profile.get(k)
    ]
    latest = last_user_message(state)

    # 조건 수집 질문에 답변 중인 턴 — intent/plan 재분류 없이 조건만 업데이트
    if state.get("question_sequence"):
        extracted_conditions = await extract_condition_values(latest)
        explicit_conditions = extract_explicit_product_conditions(latest)
        updated_conditions = merge_product_conditions(
            state.get("user_conditions", {}),
            extracted_conditions,
            explicit_conditions,
            latest,
        )
        return {
            "intent": previous_intent or "product_search",
            "user_profile": user_profile,
            "user_conditions": updated_conditions,
            "past_steps": [],
            "question_sequence": None,
            "status": "checking",
        }

    # 구매 의도는 오탐 시 리스크가 커서 LLM 호출 전에 정규식으로 선차단한다.
    if _looks_like_purchase_intent(latest) or _should_continue_purchase(state, latest):
        return {
            "intent": "purchase_prepare",
            "user_profile": user_profile,
            "status": "checking",
        }

    system_prompt = (
        "You are a Korean shopping intent classifier for soccer shoes.\n"
        f"Current intent: {previous_intent or 'none'}\n"
        f"Known profile: {', '.join(structured_items) if structured_items else 'none'}\n\n"
        "Classify the user's latest message (use the conversation history for context, e.g. "
        "pronoun/place references like '거기서', '이 제품') into ONE of:\n\n"
        "- shopping: the user wants product recommendations, seller/store info, and/or comparison of "
        "specific products. Set `requested_capabilities` to the subset of "
        "[product_search, seller_search, product_analysis] the message actually asks for — a single "
        "message can request more than one capability.\n"
        "  - product_search: general recommendation without a specific product/seller in mind.\n"
        "  - seller_search: asks WHERE to buy (store/site recommendation).\n"
        "  - product_analysis: compare/analyze specific products, or a specific seller mentioned together "
        "with a product name.\n"
        "- product_guide: educational buying guidance (e.g. FG/AG/TF 차이, 포지션별 스터드), not a live "
        "product search. `requested_capabilities` must be empty.\n"
        "- chitchat: anything else — greetings, unrelated questions, or complaints/comments that merely "
        "mention a product word without asking to search/buy. `requested_capabilities` must be empty.\n\n"
        "IMPORTANT: a purchase-intent phrase like '구매하려고', '사려고', '살래' by itself is NOT a "
        "seller_search request — it only signals the user wants to buy something. Only include "
        "seller_search when the user asks WHERE to buy (어디서, 판매처, 파는 곳 등). "
        "If intent is shopping, requested_capabilities must be non-empty.\n\n"
        "## Examples\n"
        "1) '나이키 10만원대 축구화 추천해주고 어디서 파는지도 알려줘' -> intent=shopping, "
        "requested_capabilities=[product_search, seller_search]\n"
        "2) (직전 AI 턴이 판매처 목록을 보여줌) '거기서 제일 싼 거 분석해줘' -> intent=shopping, "
        "requested_capabilities=[product_analysis]\n"
        "3) '나이키 축구화를 구매하려고 하는데 어떤 게 좋을까? 공격수이거든' -> intent=shopping, "
        "requested_capabilities=[product_search] (NOT seller_search — 어디서 살지가 아니라 뭘 살지를 묻는 것), "
        "conditions.position='공격수'\n"
        "4) 'FG랑 TF 차이가 뭐야?' -> intent=product_guide, requested_capabilities=[]\n"
        "5) '공격수는 축구화 고를 때 뭘 우선으로 봐야 해?' -> intent=product_guide, "
        "requested_capabilities=[] (특정 브랜드/상품 없이 선택 기준을 묻는 질문 — product_search 아님)\n"
        "6) '포지션별로는 어떤 스터드를 사용하는 게 좋아?' -> intent=product_guide, "
        "requested_capabilities=[] (추천이 아니라 일반적인 기준을 묻는 것)\n"
        "7) (직전 AI 턴이 특정 상품을 추천함) '그럼 TF는?' -> intent=shopping, "
        "requested_capabilities=[product_search] (직전 추천을 다른 지면 조건으로 이어서 묻는 짧은 "
        "follow-up — 'FG랑 TF 차이가 뭐야?'처럼 지면 종류 자체를 설명해달라는 게 아니라 그 지면용 "
        "상품을 다시 추천해달라는 것이므로 product_guide 아님), conditions.surface='TF'\n"
        "8) 'ㅎㅇ 오늘 날씨 좋다' -> intent=chitchat, requested_capabilities=[]\n\n"
        "conditions.surface is ONLY a ground type: FG/AG/TF/HG/IC/MG/SG. conditions.seller is ONLY a "
        "shop/marketplace name (e.g. 크레이지11, 사커붐, 레드사커, 카포스토어). A shop name mentioned with "
        "'~에서' (e.g. '크레이지11에서 비교해줘') belongs in conditions.seller, never conditions.surface — "
        "do not put a seller name into surface just because it doesn't look like a recognizable brand/model.\n\n"
        "Extract only conditions explicitly stated in the latest user request. "
        "Each of product_name/seller holds AT MOST ONE value drawn from the user's own latest "
        "wording — never combine multiple candidates listed in earlier assistant tables/messages "
        "into one field, and never carry over a value the user did not just state."
    )
    history = [
        message
        for message in state.get("messages", [])
        if isinstance(message, (HumanMessage, AIMessage))
    ][-6:]
    extractor = llm.with_structured_output(ExtractionResult)
    result = cast(
        ExtractionResult,
        await extractor.ainvoke([SystemMessage(content=system_prompt), *history]),
    )

    explicit_conditions = extract_explicit_product_conditions(latest)
    updated_conditions = merge_product_conditions(
        state.get("user_conditions", {}),
        result.conditions.model_dump(),
        explicit_conditions,
        latest,
    )

    capabilities = list(result.requested_capabilities)
    if {"product_search", "seller_search"} <= set(capabilities) and not any(
        _asks_for_seller(str(message.content))
        for message in history
        if isinstance(message, HumanMessage)
    ):
        capabilities.remove("seller_search")

    intent: str
    if result.intent == "shopping":
        # 조건 수집 게이트(check_conditions)가 어떤 capability의 필수 조건을 먼저 물을지 결정하는
        # 우선순위. 실제 실행 순서는 supervisor_node가 매 턴 다시 판단하므로, 여기서는 게이트용
        # 우선순위 하나만 고정한다.
        ordered = [step for step in _CAPABILITY_PRIORITY if step in capabilities]
        intent = ordered[0] if ordered else "chitchat"
    else:
        intent = result.intent

    return {
        "intent": intent,
        "user_profile": user_profile,
        "user_conditions": updated_conditions,
        "requested_capabilities": capabilities,
        "past_steps": [],
        "status": "checking",
    }
