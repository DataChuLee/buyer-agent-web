"""보관 기한이 지난 배송 정보를 대화 기록(체크포인트)에서 지운다.

체크포인트는 단계마다 쌓이고 이름·주소가 상태, 메시지, 중간 쓰기에 흩어져 있어 값만 골라 지울 수 없다.
그래서 마지막 상태에서 배송 정보를 뺀 뒤, 스레드 기록을 통째로 지우고 그 상태 하나만 다시 저장한다.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.agent.thread_activity import purging

logger = logging.getLogger(__name__)

RETENTION = timedelta(hours=24)
CHECK_INTERVAL_SECONDS = 60 * 60
# 대화 중인 스레드를 지우고 다시 쓰면 진행 중인 턴과 섞이므로, 잠시 조용한 스레드만 처리한다
_IDLE = timedelta(minutes=10)
REDACTED = "[보관 기한이 지나 삭제된 배송 정보]"
_SHIPPING_CHANNELS = ("shipping_info", "checkout_session", "purchase_trace")


def contains_shipping_keyword(text: str) -> bool:
    normalized = str(text or "")
    return bool(
        re.search(r"\d{2,4}-?\d{3,4}-?\d{4}", normalized)
        or any(
            keyword in normalized
            for keyword in ["주소", "상세주소", "배송지", "받는", "수령인"]
        )
    )


def next_purchase_trace(state: Any) -> dict:
    """구매 준비 노드가 읽은 사용자 메시지를 기록한다. 이름만 적은 답처럼 형태로 못 찾는 것도 지우기 위해서다."""
    ids = list((state.get("purchase_trace") or {}).get("message_ids") or [])
    latest = next(
        (m for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), None
    )
    # 분석 카드에서 골라 바로 넘어온 경우 마지막 사용자 메시지는 구매 전 질문이라 기록하지 않는다
    is_new = latest is not None and latest is state["messages"][-1]
    if latest is not None and is_new and latest.id and latest.id not in ids:
        ids.append(latest.id)
    return {"message_ids": ids, "updated_at": datetime.now(timezone.utc).isoformat()}


def redact_state(values: dict[str, Any]) -> dict[str, Any]:
    ids = set((values.get("purchase_trace") or {}).get("message_ids") or [])
    details = [
        text
        for value in (values.get("shipping_info") or {}).values()
        if len(text := str(value or "").strip()) >= 2
    ]

    def redact(message: BaseMessage) -> BaseMessage:
        content = str(message.content)
        if (
            message.id in ids
            or any(text in content for text in details)
            or (
                isinstance(message, HumanMessage) and contains_shipping_keyword(content)
            )
        ):
            return message.model_copy(update={"content": REDACTED})
        return message

    return {
        **values,
        "messages": [redact(message) for message in values.get("messages") or []],
        **dict.fromkeys(_SHIPPING_CHANNELS),
        "purchase_status": None,
        "purchase_missing_fields": [],
    }


async def _purge_thread(graph: Any, thread_id: str, now: datetime) -> bool:
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = await graph.aget_state(config)
    last_active = datetime.fromisoformat(snapshot.created_at)
    trace = snapshot.values.get("purchase_trace") or {}
    # 이 기능 전에 저장된 대화에는 구매 시각이 없어 마지막 활동 시각을 쓴다
    purchased_at = datetime.fromisoformat(
        trace.get("updated_at") or snapshot.created_at
    )
    if now - purchased_at < RETENTION or now - last_active < _IDLE:
        return False
    values = redact_state(snapshot.values)
    # 다시 저장하다 실패하면 삭제도 취소되도록 한 트랜잭션에서 처리한다
    async with (
        graph.checkpointer.conn.connection() as connection,
        connection.transaction(),
    ):
        scoped = copy.copy(graph)
        scoped.checkpointer = AsyncPostgresSaver(
            connection, serde=graph.checkpointer.serde
        )
        await scoped.checkpointer.adelete_thread(thread_id)
        # 마지막 노드로 저장해, 다음 메시지가 새 턴으로 시작되게 한다
        await scoped.aupdate_state(config, values, as_node="queue_user_memory_save")
    return True


async def purge_expired_shipping_info(graph: Any, now: datetime | None = None) -> int:
    """기한이 지난 스레드의 배송 정보를 지우고 처리한 수를 돌려준다. Postgres 저장일 때만 동작한다."""
    pool = getattr(graph.checkpointer, "conn", None)
    if pool is None:
        return 0
    now = now or datetime.now(timezone.utc)
    async with pool.connection() as connection:
        cursor = await connection.execute(
            "SELECT DISTINCT thread_id FROM checkpoint_blobs"
            " WHERE channel = ANY(%s) AND checkpoint_ns = ''",
            (list(_SHIPPING_CHANNELS),),
        )
        thread_ids = [row[0] for row in await cursor.fetchall()]
    purged = 0
    for thread_id in thread_ids:
        try:
            # 채팅 중인 대화는 다음 주기에 다시 본다
            with purging(thread_id) as acquired:
                if acquired:
                    purged += await _purge_thread(graph, thread_id, now)
        except Exception:
            # 예외 원문에 저장된 값이 섞일 수 있어 종류만 남긴다. 다음 주기에 다시 시도한다
            logger.error("failed to purge shipping info", exc_info=False)
    return purged


async def run_shipping_retention(graph: Any) -> None:
    while True:
        try:
            if purged := await purge_expired_shipping_info(graph):
                logger.info("purged shipping info from %d conversations", purged)
        except Exception:
            logger.exception("shipping info retention check failed")
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
