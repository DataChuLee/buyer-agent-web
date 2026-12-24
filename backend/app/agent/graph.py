from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from typing import cast
from uuid import uuid4

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel

from app.agent.condition_extraction import extract_conditions_and_intent
from app.agent.orchestration import (
    product_analysis_worker_node,
    product_search_worker_node,
    seller_search_worker_node,
    supervisor_node,
)
from app.agent.shipping_retention import (
    contains_shipping_keyword,
    next_purchase_trace,
)
from app.agent.state import BuyerAgentStateV2, UserProfile, last_user_message
from app.checkout.checkout_adapter import (
    SUPPORTED_CHECKOUT_SELLERS,
    build_checkout_session_payload,
    get_checkout_adapter,
)
from app.domain.condition_sanitization import (
    normalize_profile,
    sanitize_condition_map,
    sanitize_optional_text,
)
from app.domain.seller_normalization import (
    find_seller_displays_in_query,
    normalize_seller_display,
)

load_dotenv()

logger = logging.getLogger(__name__)

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

# LLM에 보내는 최근 메시지 수 (docs/specs/recent-messages.md). 저장된 대화는 줄이지 않는다.
# 프로필 저장은 조건 질문·구매 단계로 끝난 턴에서 실행되지 않으므로 더 많이 읽는다.
_ANSWER_MESSAGE_LIMIT = 10
_PROFILE_MESSAGE_LIMIT = 20
_PROFILE_LOAD_TIMEOUT_SECONDS = 3

_CHITCHAT_SYSTEM = "당신은 축구화 구매를 돕는 한국어 챗봇입니다."
_PRODUCT_GUIDE_SYSTEM = (
    "당신은 축구화 구매 가이드 전문가입니다. "
    "FG/AG/TF/IC 지면 선택, 포지션별 추천, 브랜드 특징, 스터드 종류 등 "
    "일반적인 구매 가이드를 안내합니다. "
    "실제 재고·가격은 알 수 없으므로 상품 검색은 하지 않습니다. "
    "한국어로 답하세요."
)

_CONDITION_QUESTIONS: dict[str, dict] = {
    "budget": {
        "question": "예산대를 알려주세요.",
        "options": [
            {
                "label": "10만원대",
                "value": "10만원대",
                "description": "100,000원부터 199,999원 사이",
            },
            {
                "label": "20만원 이하",
                "value": "20만원 이하",
                "description": "가격을 넓혀 후보를 더 찾습니다",
            },
            {
                "label": "30만원 이하",
                "value": "30만원 이하",
                "description": "엘리트급 모델까지 확인합니다",
            },
            {
                "label": "가격 무관",
                "value": "가격 무관",
                "description": "가격 필터를 적용하지 않습니다",
            },
        ],
    },
    "surface": {
        "question": "주로 어떤 구장에서 신으시나요?",
        "options": [
            {"label": "FG", "value": "FG", "description": "천연잔디용 스터드"},
            {"label": "AG", "value": "AG", "description": "긴 인조잔디용 스터드"},
            {"label": "TF", "value": "TF", "description": "풋살장/짧은 인조잔디용"},
            {"label": "IC", "value": "IC", "description": "실내 코트용"},
            {
                "label": "잘 모르겠어요",
                "value": "지면 모름",
                "description": "여러 지면 조건으로 넓혀 찾습니다",
            },
        ],
    },
    "brand": {
        "question": "선호 브랜드가 있나요?",
        "options": [
            {
                "label": "나이키",
                "value": "나이키",
                "description": "머큐리얼, 팬텀, 티엠포 중심",
            },
            {
                "label": "아디다스",
                "value": "아디다스",
                "description": "F50, 프레데터, 코파 중심",
            },
            {"label": "푸마", "value": "푸마", "description": "울트라, 퓨처 중심"},
            {"label": "미즈노", "value": "미즈노", "description": "모렐리아 중심"},
            {
                "label": "상관없음",
                "value": "브랜드 무관",
                "description": "브랜드 필터를 적용하지 않습니다",
            },
        ],
    },
    "position": {
        "question": "주 포지션을 알려주세요.",
        "options": [
            {
                "label": "공격수",
                "value": "공격수",
                "description": "스피드/슈팅 성향을 우선합니다",
            },
            {
                "label": "미드필더",
                "value": "미드필더",
                "description": "터치/패스 안정성을 우선합니다",
            },
            {
                "label": "수비수",
                "value": "수비수",
                "description": "접지력/안정성을 우선합니다",
            },
            {
                "label": "골키퍼",
                "value": "골키퍼",
                "description": "반응/안정성을 우선합니다",
            },
            {
                "label": "상관없음",
                "value": "포지션 무관",
                "description": "포지션 조건을 적용하지 않습니다",
            },
        ],
    },
}
_PRODUCT_SEARCH_REQUIRED_CONDITIONS = ["brand", "budget", "surface"]


class PurchaseExtractionResult(BaseModel):
    product_index: int | None = None
    product_name: str | None = None
    product_url: str | None = None
    size: str | None = None
    recipient_name: str | None = None
    phone: str | None = None
    address: str | None = None
    detail_address: str | None = None


_purchase_parser = llm.with_structured_output(PurchaseExtractionResult)

# 장기 프로필은 LangMem 의 메모리 매니저 대신 "유저당 고정 키 1건" 직접 upsert 로 관리한다.
# (과거 LangMem 방식은 ① enable_inserts=False 로 신규 프로필 미생성, ② 저장이 그래프 컨텍스트
#  밖 create_task 에서 돌아 get_store() 실패, ③ 인덱스 없는 store 라 매 턴 중복 INSERT 누적 →
#  load 가 오래된 프로필을 집는 문제가 겹쳐 장기 기억이 동작하지 않았다.)
_PROFILE_KEY = "profile"
_PROFILE_FIELDS = [
    "brand",
    "budget",
    "surface",
    "position",
    "age_group",
    "product_name",
    "seller",
]
_profile_extractor = llm.with_structured_output(UserProfile)
_PROFILE_EXTRACT_SYSTEM = (
    "다음 대화에서 사용자에 대해 알 수 있는 정보를 추출하세요: "
    "이름(name), 선호 브랜드(brand), 예산(budget), 선호 지면(surface), 포지션(position), "
    "연령대(age_group), 관심 상품(product_name), 선호 판매처(seller), "
    "플레이 스타일(play_style), 신체 특징(physical_traits). "
    "대화에서 명시적으로 드러난 항목만 채우고, 알 수 없는 항목은 비워 두세요(추측 금지). "
    "사용자가 자신의 정보나 선호로 말한 값, 찾아 달라고 한 조건(예: '나이키 10만원대 찾아줘'), "
    "챗봇의 질문에 답한 값은 채우세요. 차이나 특징을 묻는 질문이나 비교에만 나온 브랜드·지면은 "
    "선호가 아니므로 채우지 마세요(예: 'FG랑 AG 차이가 뭐야?')."
)


def _merge_profiles(existing: dict, new: dict) -> dict:
    """기존 프로필에 새로 추출한 프로필을 병합. 스칼라는 새 값이 있으면 덮어쓰고(없으면 유지),
    리스트는 합집합으로 누적한다."""
    merged = dict(existing or {})
    for key, value in (new or {}).items():
        if isinstance(value, list):
            if value:
                combined = list(dict.fromkeys([*(merged.get(key) or []), *value]))
                merged[key] = combined
        elif value not in (None, ""):
            merged[key] = value
    return merged


def _extract_profile_content(raw: object) -> dict:
    if isinstance(raw, dict):
        return raw.get("content", raw)
    return {}


async def load_user_memory(state: BuyerAgentStateV2, store: BaseStore) -> dict:
    if state.get("user_profile") is not None:
        return {}

    namespace = ("users", state["user_id"], "profile")
    item = await store.aget(namespace, _PROFILE_KEY)
    profile = normalize_profile(_extract_profile_content(item.value) if item else {})
    profile_as_conditions = {
        key: profile[key] for key in _PROFILE_FIELDS if profile.get(key)
    }
    merged_conditions = {
        **profile_as_conditions,
        **sanitize_condition_map(state.get("user_conditions", {})),
    }
    return {"user_profile": profile, "user_conditions": merged_conditions}


def _sanitize_messages_for_memory(messages: list) -> list:
    sanitized = []
    for message in messages:
        if isinstance(message, HumanMessage) and contains_shipping_keyword(
            str(message.content)
        ):
            sanitized.append(HumanMessage(content="[purchase pii omitted]"))
        else:
            sanitized.append(message)
    return sanitized


async def save_user_memory(state: BuyerAgentStateV2, store: BaseStore) -> dict:
    try:
        messages = _sanitize_messages_for_memory(
            state.get("messages", [])[-_PROFILE_MESSAGE_LIMIT:]
        )
        if not messages:
            return {}
        extracted = cast(
            UserProfile,
            await _profile_extractor.ainvoke(
                [SystemMessage(content=_PROFILE_EXTRACT_SYSTEM), *messages]
            ),
        )
        new_profile = normalize_profile(extracted.model_dump())

        namespace = ("users", state["user_id"], "profile")
        existing_item = await store.aget(namespace, _PROFILE_KEY)
        existing = (
            _extract_profile_content(existing_item.value) if existing_item else {}
        )

        merged = _merge_profiles(existing, new_profile)
        if merged == existing:
            # 새로 추가된 정보가 없으면 불필요한 쓰기 생략
            return {"user_profile": normalize_profile(merged)} if merged else {}

        await store.aput(
            namespace, _PROFILE_KEY, {"kind": "UserProfile", "content": merged}
        )
        return {"user_profile": normalize_profile(merged)}
    except Exception:
        return {}


# 백그라운드 메모리 저장 태스크의 강참조 보관소.
# asyncio.create_task 의 반환값을 어딘가에 잡아두지 않으면 GC 가 실행 도중 태스크를 회수해
# 프로필 저장이 조용히 누락될 수 있다(파이썬 공식 문서 경고). 완료 시 콜백으로 제거한다.
_pending_memory_saves: set[asyncio.Task] = set()


async def queue_user_memory_save(state: BuyerAgentStateV2, store: BaseStore) -> dict:
    task = asyncio.create_task(save_user_memory(state.copy(), store))
    _pending_memory_saves.add(task)
    task.add_done_callback(_pending_memory_saves.discard)
    return {}


def check_conditions(state: BuyerAgentStateV2) -> dict:
    intent = state.get("intent", "")
    conditions = state.get("user_conditions", {})
    # search_result는 구버전 필드로, 지금 orchestration(app/agent/orchestration/workers.py)은 그 값을
    # 쓰지 않고 대신 selected_series/last_products/products에 직전 검색 결과를 남긴다.
    has_prior_product_context = bool(
        state.get("selected_series")
        or state.get("last_products")
        or state.get("products")
    )
    missing: list[str] = []

    if intent == "product_search":
        missing.extend(
            key
            for key in _PRODUCT_SEARCH_REQUIRED_CONDITIONS
            if not conditions.get(key)
        )
    elif intent == "seller_search":
        if not (has_prior_product_context or conditions.get("product_name")):
            missing.append("상품명 또는 이전 검색 결과")
    elif intent == "product_analysis":
        if not (has_prior_product_context or conditions.get("product_name")):
            missing.append("비교할 상품명 또는 이전 검색 결과")

    return {
        "missing_conditions": missing,
        "status": "waiting_input" if missing else "responding",
    }


def route_after_check(state: BuyerAgentStateV2) -> str:
    if state["missing_conditions"]:
        return "ask_missing_node"
    if state["intent"] in {"product_search", "seller_search", "product_analysis"}:
        return "supervisor_node"
    return {
        "purchase_prepare": "purchase_prepare_node",
        "product_guide": "product_guide_node",
        "chitchat": "chitchat_node",
    }.get(state["intent"], "chitchat_node")


def ask_missing_node(state: BuyerAgentStateV2) -> dict:
    effective_intent = state.get("intent", "")
    if effective_intent == "product_search":
        conditions = state.get("user_conditions", {})
        requested_missing = [
            key
            for key in state.get("missing_conditions", [])
            if key in _CONDITION_QUESTIONS
        ]
        remaining = requested_missing or [
            key
            for key in _PRODUCT_SEARCH_REQUIRED_CONDITIONS
            if not conditions.get(key)
        ]
        if remaining:
            sequence = [
                {
                    "key": key,
                    "question": _CONDITION_QUESTIONS[key]["question"],
                    "options": _CONDITION_QUESTIONS[key]["options"],
                }
                for key in remaining
            ]
            first = sequence[0]
            return {
                "messages": [AIMessage(content=first["question"])],
                "status": "waiting_input",
                "question_options": first["options"],
                "question_sequence": sequence,
            }

    missing = ", ".join(state.get("missing_conditions", []))
    return {
        "messages": [AIMessage(content=f"추가로 필요한 정보가 있어요: {missing}")],
        "status": "waiting_input",
        "question_options": None,
        "question_sequence": None,
    }


def _normalize_purchase_product(item: dict | None) -> dict | None:
    if not item:
        return None
    product_url = sanitize_optional_text(item.get("url") or item.get("product_url"))
    if not product_url:
        return None
    return {
        "product_key": product_url,
        "product_url": product_url,
        "url": product_url,
        "name": sanitize_optional_text(item.get("name")),
        "seller": normalize_seller_display(item.get("seller", "")) or None,
        "price": sanitize_optional_text(item.get("price")),
        "size": sanitize_optional_text(item.get("size")),
        "available_size": sanitize_optional_text(
            item.get("size") or item.get("available_size")
        ),
        "selected_size": sanitize_optional_text(item.get("selected_size")),
        "quantity": 1,
    }


def _normalize_analysis_key(value: str | None) -> str:
    return re.sub(r"[\W_]+", "", str(value or "").lower())


async def _extract_purchase_fields(
    message: str, analysis: list[dict] | None
) -> PurchaseExtractionResult:
    product_lines = [
        f"{idx}. {item.get('name')} / seller={item.get('seller')} / url={item.get('product_url') or item.get('url')}"
        for idx, item in enumerate(analysis or [], start=1)
    ]
    return cast(
        PurchaseExtractionResult,
        await _purchase_parser.ainvoke(
            [
                SystemMessage(
                    content=(
                        "Extract purchase preparation fields from the latest Korean user message. "
                        "Use product_index only when the user refers to first, second, nth item."
                    )
                ),
                HumanMessage(
                    content=f"[Products]\n{chr(10).join(product_lines)}\n\n[Message]\n{message}"
                ),
            ]
        ),
    )


def _mentioned_sellers(message: str) -> list[str]:
    return [normalize_seller_display(s) for s in find_seller_displays_in_query(message)]


def _requested_product(
    items: list[dict], extracted: PurchaseExtractionResult, message: str
) -> dict | None:
    if extracted.product_url:
        for item in items:
            if (item.get("product_url") or item.get("url")) == extracted.product_url:
                return item
    if extracted.product_name:
        target = _normalize_analysis_key(extracted.product_name)
        same_name = [
            item
            for item in items
            if _normalize_analysis_key(item.get("name")) == target
        ]
        # 같은 상품을 여러 판매처가 팔면, 메시지에서 말한 판매처의 상품을 고른다
        sellers = _mentioned_sellers(message)
        for item in same_name:
            if normalize_seller_display(item.get("seller") or "") in sellers:
                return item
        if same_name:
            return same_name[0]
    if extracted.product_index and 1 <= extracted.product_index <= len(items):
        return items[extracted.product_index - 1]
    return None


_ORDINAL_RE = re.compile(r"\d+\s*번째?(?!지|길)|(?:첫|두|세|네|다섯)\s*번째")
_SWITCH_RE = re.compile(
    r"바꿔|바꾸|바꿀|변경|말고|대신|다른|구매|구입|살게|살래|주문|할게|할래|하자|갈게"
)


def _mentions_ordinal(message: str, extracted: PurchaseExtractionResult) -> bool:
    """상품 번호를 말했는지. "강남역 3번 출구"처럼 주소로 뽑힌 부분에 있는 번호는 세지 않는다."""
    in_message, in_address, in_detail = (
        Counter(re.sub(r"\s", "", match) for match in _ORDINAL_RE.findall(text))
        for text in (message, extracted.address or "", extracted.detail_address or "")
    )
    # 같은 번호가 두 주소 칸에 겹쳐 뽑히기도 해서 더하지 않고 큰 쪽만 뺀다
    return bool(in_message - (in_address | in_detail))


def _mentions_product(
    message: str,
    requested: dict,
    current: dict,
    extracted: PurchaseExtractionResult,
) -> bool:
    """LLM이 배송지 답변에서 상품을 잘못 뽑기도 해서, 메시지에 그 상품을 가리키는 말이 있는지 본다."""
    seller = normalize_seller_display(requested.get("seller") or "")
    if _mentions_ordinal(message, extracted) or (
        seller != normalize_seller_display(current.get("seller") or "")
        and seller in _mentioned_sellers(message)
    ):
        return True
    # 띄어쓰기가 달라도 찾도록 공백·기호를 빼고 비교한다
    text = _normalize_analysis_key(message)
    words = [_normalize_analysis_key(w) for w in str(requested.get("name")).split()]
    current_words = {
        _normalize_analysis_key(w) for w in str(current.get("name")).split()
    }
    for previous, word in zip(["", *words], words):
        if word in current_words:
            continue
        # 숫자나 한 글자는 사이즈·주소와 구분되지 않아 앞 단어와 붙여서 찾는다("베이퍼15")
        clue = previous + word if word.isdigit() or len(word) < 2 else word
        if len(clue) >= 2 and not clue.isdigit() and clue in text:
            return True
    return False


def _resolve_selected_product(
    analysis: list[dict] | None,
    existing: dict | None,
    extracted: PurchaseExtractionResult,
    new_message: str,
) -> dict | None:
    """구매할 상품. None이면 어느 상품인지 되묻는다."""
    items = analysis or []
    current = _normalize_purchase_product(existing)
    requested = _normalize_purchase_product(
        _requested_product(items, extracted, new_message)
    )
    if current is None:
        if requested is None and len(items) == 1:
            return _normalize_purchase_product(items[0])
        return requested
    if not new_message:
        return current
    if requested and requested["url"] != current["url"]:
        if _mentions_product(new_message, requested, current, extracted):
            return requested
        differs, other_seller = True, False
    else:
        # 보여준 목록에 없는 상품이나 다른 판매처를 말한 경우
        name = _normalize_analysis_key(extracted.product_name)
        seller = normalize_seller_display(current.get("seller") or "")
        other_seller = bool(set(_mentioned_sellers(new_message)) - {seller})
        differs = other_seller or (
            requested is None
            and bool(
                extracted.product_index
                or name
                and name not in _normalize_analysis_key(current.get("name"))
            )
        )
    # 다른 상품을 원하는 것 같은데 확실하지 않으면, 이전 상품으로 결제를 준비하지 않고 되묻는다.
    # 사이즈·배송 답변에서 LLM이 상품까지 잘못 뽑은 경우만 이전 상품을 유지한다
    is_other_answer = any(
        sanitize_optional_text(getattr(extracted, key))
        for key in ("size", "recipient_name", "phone", "address", "detail_address")
    ) and not (
        _SWITCH_RE.search(new_message) or _mentions_ordinal(new_message, extracted)
    )
    return None if differs and (other_seller or not is_other_answer) else current


def _merge_shipping_info(
    existing: dict | None, extracted: PurchaseExtractionResult
) -> dict:
    shipping_info = dict(existing or {})
    for key in ["recipient_name", "phone", "address", "detail_address"]:
        value = sanitize_optional_text(getattr(extracted, key))
        if value:
            shipping_info[key] = value
    return shipping_info


def _compute_purchase_missing_fields(
    selected_product: dict | None, shipping_info: dict | None
) -> list[str]:
    if not selected_product:
        return ["selected_product"]
    missing = []
    if not sanitize_optional_text(selected_product.get("selected_size")):
        missing.append("size")
    shipping_info = shipping_info or {}
    for key in ["recipient_name", "phone", "address", "detail_address"]:
        if not sanitize_optional_text(shipping_info.get(key)):
            missing.append(key)
    return missing


def _purchase_followup_question(
    missing_fields: list[str],
    analysis: list[dict] | None,
    selected_product: dict | None = None,
) -> str:
    first = missing_fields[0]
    if first == "selected_product":
        options = "\n".join(
            f"{idx}. {item.get('name')}"
            for idx, item in enumerate(analysis or [], start=1)
        )
        return (
            "구매할 상품을 먼저 확정할게요. 몇 번째 상품으로 진행할지 알려주세요."
            if not options
            else f"구매할 상품을 먼저 확정할게요. 몇 번째 상품으로 진행할지 알려주세요.\n\n{options}"
        )
    prompts = {
        "size": f"'{(selected_product or {}).get('name') or '선택한 상품'}' 주문을 준비할게요. "
        "주문할 사이즈를 알려주세요.",
        "recipient_name": "받는 분 성함을 알려주세요.",
        "phone": "연락처를 알려주세요.",
        "address": "배송지 주소를 알려주세요.",
        "detail_address": "상세 주소를 알려주세요.",
    }
    return prompts[first]


async def purchase_prepare_node(state: BuyerAgentStateV2) -> dict:
    return {
        **await _prepare_purchase(state),
        "purchase_trace": next_purchase_trace(state),
    }


async def _prepare_purchase(state: BuyerAgentStateV2) -> dict:
    latest_message = last_user_message(state)
    # analysis는 새 메시지마다 비워지므로, 보여준 카드를 보관한 last_analysis에서 번호·이름을 찾는다
    analysis = state.get("analysis") or state.get("last_analysis") or []
    extracted = await _extract_purchase_fields(latest_message, analysis)
    selected_product = _resolve_selected_product(
        analysis,
        state.get("selected_product"),
        extracted,
        # 분석 카드에서 막 골라서 온 경우 마지막 사용자 메시지는 고르기 전의 것이라 쓰지 않는다
        latest_message if isinstance(state["messages"][-1], HumanMessage) else "",
    )
    shipping_info = _merge_shipping_info(state.get("shipping_info"), extracted)

    if selected_product and sanitize_optional_text(extracted.size):
        selected_product["selected_size"] = sanitize_optional_text(extracted.size)

    missing_fields = _compute_purchase_missing_fields(selected_product, shipping_info)

    if "selected_product" in missing_fields and not analysis:
        return {
            "messages": [
                AIMessage(
                    content="구매할 상품을 찾지 못했어요. 먼저 분석 결과에서 상품을 골라주세요."
                )
            ],
            "active_agent": "purchase_prepare",
            "status": "done",
            # 고를 카드가 없으므로 구매 단계를 끝낸다. 그래야 다음 메시지로 분석을 받을 수 있다
            "purchase_status": None,
            "purchase_missing_fields": [],
            "selected_product": None,
            "shipping_info": shipping_info or None,
            "checkout_session": None,
        }

    if selected_product and not selected_product.get("product_url"):
        return {
            "messages": [
                AIMessage(
                    content="선택한 상품에 product_url이 없어 주문 준비를 진행할 수 없어요."
                )
            ],
            "active_agent": "purchase_prepare",
            "status": "error",
            "purchase_status": "missing_product_url",
            "purchase_missing_fields": ["selected_product"],
            "selected_product": selected_product,
            "shipping_info": shipping_info or None,
            "checkout_session": None,
            "error": "missing_product_url",
        }

    if (
        selected_product
        and selected_product.get("seller") not in SUPPORTED_CHECKOUT_SELLERS
    ):
        seller = selected_product.get("seller") or "선택한 판매처"
        return {
            "messages": [
                AIMessage(
                    content=f"{seller} 판매처는 아직 자동 주문 준비를 지원하지 않아요."
                )
            ],
            "active_agent": "purchase_prepare",
            "status": "done",
            "purchase_status": "unsupported_seller",
            "purchase_missing_fields": [],
            "selected_product": selected_product,
            "shipping_info": shipping_info or None,
            "checkout_session": None,
        }

    if missing_fields:
        return {
            "messages": [
                AIMessage(
                    content=_purchase_followup_question(
                        missing_fields, analysis, selected_product
                    )
                )
            ],
            "active_agent": "purchase_prepare",
            "status": "waiting_input",
            "purchase_status": (
                "awaiting_product_selection"
                if missing_fields[0] == "selected_product"
                else "awaiting_purchase_info"
            ),
            "purchase_missing_fields": missing_fields,
            "selected_product": selected_product,
            "shipping_info": shipping_info or None,
            "checkout_session": None,
        }

    # 상품이 없으면 missing_fields에 들어가 위에서 이미 반환된다
    assert selected_product is not None
    adapter = get_checkout_adapter(selected_product["seller"])
    checkout_session = build_checkout_session_payload(
        adapter=adapter,
        selected_product=selected_product,
        shipping_info=shipping_info,
        session_id=state["session_id"],
        user_id=state["user_id"],
        session_token=str(uuid4()),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    return {
        "messages": [
            AIMessage(
                content="주문 직전 단계까지 준비됐어요. 프론트에서 checkout_session으로 브라우저 자동화를 실행하면 됩니다."
            )
        ],
        "active_agent": "purchase_prepare",
        "status": "done",
        "purchase_status": "ready_for_checkout",
        "purchase_missing_fields": [],
        "selected_product": selected_product,
        "shipping_info": shipping_info,
        "checkout_session": checkout_session,
        "error": None,
    }


_PROFILE_LABELS = {
    "name": "이름",
    "brand": "선호 브랜드",
    "budget": "예산",
    "surface": "선호 지면",
    "position": "포지션",
    "age_group": "연령대",
    "product_name": "관심 상품",
    "seller": "선호 판매처",
    "play_style": "플레이 스타일",
    "physical_traits": "신체 특징",
}
_CONDITION_LABELS = {
    "brand": "브랜드",
    "budget": "예산",
    "surface": "지면",
    "position": "포지션",
    "age_group": "연령대",
    "product_name": "상품",
    "seller": "판매처",
    "size": "사이즈",
}


async def _latest_profile(state: BuyerAgentStateV2, store: BaseStore) -> dict:
    """저장된 최신 프로필. 상태의 프로필은 대화를 시작할 때 값이라 대화 중 저장한 정보가 없다.

    상태를 갱신하지는 않는다. 의도 분류가 상태의 프로필을 읽어, 방금 본 상품·판매처가 조건으로
    섞일 수 있기 때문이다.
    """
    profile = state.get("user_profile") or {}
    try:
        item = await asyncio.wait_for(
            store.aget(("users", state["user_id"], "profile"), _PROFILE_KEY),
            timeout=_PROFILE_LOAD_TIMEOUT_SECONDS,
        )
        if item:
            profile = _extract_profile_content(item.value)
    except Exception as exc:
        # 예외 원문에는 저장된 값이 섞일 수 있어 종류만 남긴다
        logger.warning(
            "Failed to load the latest profile (%s), using the one from the "
            "conversation start",
            type(exc).__name__,
        )
    return normalize_profile(profile)


def _labeled_text(values: dict, labels: dict[str, str]) -> str:
    return "; ".join(
        f"{label}: {', '.join(map(str, value)) if isinstance(value, list) else value}"
        for key, label in labels.items()
        if (value := values.get(key))
    )


def _known_info_text(profile: dict, conditions: dict) -> str:
    """프로필과 이번 대화의 검색 조건. 오래된 메시지는 LLM에 보내지 않으므로 여기서 전달한다.

    "FG랑 AG 차이가 뭐야?"처럼 질문에 나온 값도 조건으로 저장되므로, 조건으로 프로필을
    덮어쓰지 않고 둘을 구분해 보낸다."""
    conditions = sanitize_condition_map(conditions)
    if conditions.get("seller"):
        # 판매처 조건은 "crazy11, soccerboom" 같은 내부 코드일 수 있다
        conditions["seller"] = ", ".join(
            normalize_seller_display(code)
            for code in re.split(r"[,/]", conditions["seller"])
            if code.strip()
        )

    text = ""
    if profile_text := _labeled_text(profile, _PROFILE_LABELS):
        text += (
            "\n\n아래는 이 사용자에 대해 기억하고 있는 정보입니다. "
            "이름이나 선호를 물으면 이 정보를 활용해 답하세요.\n"
            f"[사용자 프로필] {profile_text}"
        )
    # 프로필과 값이 같은 조건은 두 번 보내지 않는다
    conditions = {k: v for k, v in conditions.items() if v != profile.get(k)}
    if condition_text := _labeled_text(conditions, _CONDITION_LABELS):
        text += (
            "\n\n아래는 이번 대화에서 사용자가 언급한 조건입니다. "
            "지금 찾는 상품은 이 조건을, 평소 선호는 사용자 프로필을 따르세요.\n"
            f"[이번 대화의 조건] {condition_text}"
        )
    return text


async def _answer(system: str, state: BuyerAgentStateV2, store: BaseStore) -> AIMessage:
    # load_user_memory가 대화 시작 때 프로필을 조건에 복사한다. 그 값이 그대로면 사용자가 이번
    # 대화에서 말한 조건이 아니므로 빼서, 대화 중 바뀐 최신 프로필을 가리지 않게 한다.
    initial_profile = state.get("user_profile") or {}
    conditions = {
        key: value
        for key, value in (state.get("user_conditions") or {}).items()
        if value != initial_profile.get(key)
    }
    system += _known_info_text(await _latest_profile(state, store), conditions)
    response = await llm.ainvoke(
        [SystemMessage(content=system), *state["messages"][-_ANSWER_MESSAGE_LIMIT:]]
    )
    return AIMessage(content=response.content)


async def chitchat_node(state: BuyerAgentStateV2, store: BaseStore) -> dict:
    return {
        "messages": [await _answer(_CHITCHAT_SYSTEM, state, store)],
        "active_agent": None,
        "status": "done",
    }


async def product_guide_node(state: BuyerAgentStateV2, store: BaseStore) -> dict:
    return {
        "messages": [await _answer(_PRODUCT_GUIDE_SYSTEM, state, store)],
        "active_agent": "product_guide",
        "status": "done",
        "products": None,
        "sellers": None,
        "analysis": None,
    }


def _build_graph(checkpointer, store: BaseStore):
    builder = StateGraph(BuyerAgentStateV2)
    builder.add_node("load_user_memory", load_user_memory)
    builder.add_node("extract_conditions_and_intent", extract_conditions_and_intent)
    builder.add_node("check_conditions", check_conditions)
    builder.add_node("ask_missing_node", ask_missing_node)
    # supervisor_node/worker 노드들은 Command(goto=...)로 스스로 다음 목적지를 정하므로
    # add_edge를 등록하지 않는다 (고정 plan 대신 매 턴 재판단하는 루프).
    builder.add_node("supervisor_node", supervisor_node)
    builder.add_node("product_search_worker_node", product_search_worker_node)
    builder.add_node("seller_search_worker_node", seller_search_worker_node)
    builder.add_node("product_analysis_worker_node", product_analysis_worker_node)
    builder.add_node("product_guide_node", product_guide_node)
    builder.add_node("purchase_prepare_node", purchase_prepare_node)
    builder.add_node("chitchat_node", chitchat_node)
    builder.add_node("queue_user_memory_save", queue_user_memory_save)

    builder.add_edge(START, "load_user_memory")
    builder.add_edge("load_user_memory", "extract_conditions_and_intent")
    builder.add_edge("extract_conditions_and_intent", "check_conditions")
    builder.add_conditional_edges(
        "check_conditions",
        route_after_check,
        {
            "ask_missing_node": "ask_missing_node",
            "supervisor_node": "supervisor_node",
            "product_guide_node": "product_guide_node",
            "purchase_prepare_node": "purchase_prepare_node",
            "chitchat_node": "chitchat_node",
        },
    )

    builder.add_edge("ask_missing_node", END)
    builder.add_edge("purchase_prepare_node", END)
    builder.add_edge("chitchat_node", "queue_user_memory_save")
    builder.add_edge("product_guide_node", "queue_user_memory_save")
    builder.add_edge("queue_user_memory_save", END)
    return builder.compile(checkpointer=checkpointer, store=store)


# 커넥션 풀을 모듈 레벨에 보관해 프로세스 수명 동안 유지(GC/조기 close 방지).
_checkpointer_pool = None
_store_pool = None


def _is_on(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


async def build_graph():
    global _checkpointer_pool, _store_pool
    db_url = os.environ.get("DATABASE_URL")
    if not db_url and not _is_on("ALLOW_IN_MEMORY_STATE"):
        raise RuntimeError(
            "DATABASE_URL is not set, refusing to start: conversations would be lost on "
            "restart. Set it, or set ALLOW_IN_MEMORY_STATE=1 on a local machine."
        )
    if db_url:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from langgraph.store.postgres.aio import AsyncPostgresStore
        from psycopg_pool import AsyncConnectionPool

        # 단일 AsyncConnection 을 여러 코루틴(동시 요청 + 백그라운드 메모리 저장)이 공유하면
        # psycopg 가 "the connection is busy" 로 실패하고, 그 결과 체크포인트(단기 기억)/
        # 스토어(장기 기억) 쓰기·읽기가 조용히 누락돼 대화 기억이 끊긴다.
        # → 풀에서 코루틴마다 별도 커넥션을 빌려 쓰도록 구성한다.
        # prepare_threshold=0: Supabase 풀러 호환(prepared statement 충돌 방지).
        pool_kwargs = {"autocommit": True, "prepare_threshold": 0}
        _checkpointer_pool = AsyncConnectionPool(
            db_url, min_size=1, max_size=10, kwargs=pool_kwargs, open=False
        )
        _store_pool = AsyncConnectionPool(
            db_url, min_size=1, max_size=5, kwargs=pool_kwargs, open=False
        )
        await _checkpointer_pool.open()
        await _store_pool.open()

        checkpointer = AsyncPostgresSaver(_checkpointer_pool)
        await checkpointer.setup()

        store = AsyncPostgresStore(_store_pool)
        await store.setup()
    else:
        logger.warning("DATABASE_URL is not set: conversations live in memory only")
        checkpointer = MemorySaver()
        store = InMemoryStore()

    return _build_graph(checkpointer, store)


graph = None
