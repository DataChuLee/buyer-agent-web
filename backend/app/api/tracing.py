"""LangSmith로 보내는 추적 기록에서 대화 내용을 뺀다.

구매 대화에는 이름·연락처·주소가 있고, 이름만 적은 답처럼 형태로 찾아 가릴 수 없는 것도 있다.
그래서 기본값은 내용을 보내지 않고 실행 순서·시간·토큰 수만 남긴다.
"""

import logging
import os
from typing import Any

from langsmith import Client
from langsmith.run_trees import configure

logger = logging.getLogger(__name__)


class ContentFreeClient(Client):
    """입력·출력 숨김 옵션이 다루지 않는 스트리밍 토큰(events)과 예외 원문(error)까지 뺀다."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs, hide_inputs=True, hide_outputs=True)

    def create_run(self, *args: Any, **kwargs: Any) -> None:
        super().create_run(*args, **_without_content(kwargs))

    def update_run(self, *args: Any, **kwargs: Any) -> None:
        super().update_run(*args, **_without_content(kwargs))


def _without_content(kwargs: dict[str, Any]) -> dict[str, Any]:
    cleaned = {**kwargs}
    if "events" in cleaned:
        cleaned["events"] = None
    if cleaned.get("error"):
        cleaned["error"] = "error (content hidden)"
    return cleaned


def hide_trace_content() -> None:
    """추적을 켠 뒤, 그래프를 만들기 전에 부른다."""
    if os.getenv("LANGSMITH_TRACE_CONTENT", "").strip().lower() in {"1", "true", "yes"}:
        logger.warning(
            "LANGSMITH_TRACE_CONTENT is set: conversations, including shipping "
            "details, are sent to LangSmith"
        )
        return
    configure(client=ContentFreeClient())
