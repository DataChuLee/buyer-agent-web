"""채팅과 배송 정보 정리가 같은 대화를 동시에 고쳐 쓰지 않게 한다 (서버 프로세스 하나 기준)."""

import asyncio
from collections import Counter
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

_chatting: Counter[str] = Counter()
_purging: dict[str, asyncio.Event] = {}


@asynccontextmanager
async def chatting(thread_id: str) -> AsyncIterator[None]:
    """이 대화를 정리하는 중이면 끝날 때까지 기다렸다가 채팅을 처리한다."""
    while done := _purging.get(thread_id):
        await done.wait()
    _chatting[thread_id] += 1
    try:
        yield
    finally:
        _chatting[thread_id] -= 1
        if not _chatting[thread_id]:
            del _chatting[thread_id]


@contextmanager
def purging(thread_id: str) -> Iterator[bool]:
    """채팅 중이면 False. True면 블록이 끝날 때까지 이 대화의 새 채팅이 기다린다."""
    if thread_id in _chatting or thread_id in _purging:
        yield False
        return
    done = _purging[thread_id] = asyncio.Event()
    try:
        yield True
    finally:
        del _purging[thread_id]
        done.set()
