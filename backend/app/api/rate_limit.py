"""로그인 사용자별 채팅 호출 횟수 제한 (LLM 비용 보호).

서버 메모리에서 세므로 서버 프로세스가 여러 개면 프로세스마다 따로 센다.
"""

import math
import os
import threading
import time
from collections import deque

from fastapi import HTTPException

_WINDOW_SECONDS = 60
_DEFAULT_LIMIT = 10
_MAX_IDLE_USERS = 1000


def _limit() -> int:
    raw = os.getenv("CHAT_RATE_LIMIT_PER_MINUTE", "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else _DEFAULT_LIMIT


class RateLimiter:
    def __init__(self) -> None:
        # 로그인 검증과 함께 스레드풀에서 불린다
        self._lock = threading.Lock()
        self._calls: dict[str, deque[float]] = {}

    def check(self, user_id: str) -> None:
        """한도를 넘으면 429. 거절한 요청은 횟수에 넣지 않는다."""
        now = time.monotonic()
        with self._lock:
            if len(self._calls) > _MAX_IDLE_USERS:
                self._calls = {
                    user: calls
                    for user, calls in self._calls.items()
                    if now - calls[-1] < _WINDOW_SECONDS
                }
            calls = self._calls.get(user_id) or deque()
            while calls and now - calls[0] >= _WINDOW_SECONDS:
                calls.popleft()
            if len(calls) >= _limit():
                wait = math.ceil(_WINDOW_SECONDS - (now - calls[0]))
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests",
                    headers={"Retry-After": str(max(wait, 1))},
                )
            calls.append(now)
            self._calls[user_id] = calls


chat_rate_limiter = RateLimiter()
