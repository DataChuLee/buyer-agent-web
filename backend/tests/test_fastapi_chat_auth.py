"""채팅 API가 검증된 로그인만 받고, 오류 응답에 내부 정보를 넣지 않는지 (LLM 없이 가짜 그래프로 확인).

토큰 검증 자체는 test_fastapi_auth.py가 다룬다.
"""

import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

from app.agent.thread_activity import purging  # noqa: E402
from app.api import main  # noqa: E402
from app.api.auth import get_verified_user_id  # noqa: E402
from app.api.rate_limit import RateLimiter  # noqa: E402

PATHS = ("/chat", "/chat/stream")


class FakeGraph:
    def __init__(self):
        self.error: Exception | None = None
        self.calls: list[tuple[dict, dict]] = []

    async def aget_state(self, config):
        return SimpleNamespace(interrupts=())

    def _run(self, state, config) -> dict:
        self.calls.append((state, config))
        if self.error:
            raise self.error
        return {
            **state,
            "messages": [AIMessage(content="안녕하세요")],
            "status": "done",
        }

    async def ainvoke(self, state, config):
        return self._run(state, config)

    async def astream_events(self, state, config, version):
        yield {
            "event": "on_chain_end",
            "name": "LangGraph",
            "data": {"output": self._run(state, config)},
        }


class ChatAuthTest(unittest.TestCase):
    def setUp(self):
        self.graph = FakeGraph()
        env = {
            "SUPABASE_URL": "https://project.supabase.test",
            "NEXT_PUBLIC_SUPABASE_URL": "",
            "AUTH_DISABLED": "",
            "AUTH_DISABLED_LOCAL_ONLY": "",
        }
        for patcher in (
            patch.dict(os.environ, env),
            patch.object(main, "graph", self.graph),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(main.app.dependency_overrides.clear)
        # with 문을 쓰지 않으므로 lifespan(실제 그래프 생성)은 돌지 않는다
        self.client = TestClient(main.app)

    def log_in(self, user_id: str | None):
        main.app.dependency_overrides[get_verified_user_id] = lambda: user_id

    def post(self, path: str, **body):
        return self.client.post(
            path, json={"session_id": "s1", "message": "안녕", **body}
        )

    def test_request_without_login_is_rejected(self):
        for path in PATHS:
            with self.subTest(path=path):
                self.assertEqual(self.post(path, user_id="victim").status_code, 401)
        self.assertEqual(self.graph.calls, [])

    def test_forged_login_is_rejected(self):
        headers = {"Authorization": "Bearer abc.def.ghi"}
        for path in PATHS:
            with self.subTest(path=path):
                response = self.client.post(
                    path, json={"session_id": "s1", "message": "안녕"}, headers=headers
                )
                self.assertEqual(response.status_code, 401)
        self.assertEqual(self.graph.calls, [])

    def test_missing_configuration_rejects_chat(self):
        with (
            patch.dict(os.environ, {"SUPABASE_URL": ""}),
            self.assertLogs("app.api.auth", level="ERROR"),
        ):
            for path in PATHS:
                with self.subTest(path=path):
                    self.assertEqual(self.post(path).status_code, 503)
        self.assertEqual(self.graph.calls, [])

    def test_server_does_not_start_with_auth_disabled(self):
        with (
            patch.dict(os.environ, {"AUTH_DISABLED": "1"}),
            self.assertRaisesRegex(RuntimeError, "AUTH_DISABLED"),
            TestClient(main.app),
        ):
            self.fail("server started")

    def test_verified_user_replaces_body_user(self):
        self.log_in("verified")
        for path in PATHS:
            with self.subTest(path=path):
                response = self.post(path, user_id="victim")
                self.assertEqual(response.status_code, 200)
                state, config = self.graph.calls[-1]
                self.assertEqual(state["user_id"], "verified")
                self.assertEqual(config["configurable"]["thread_id"], "verified:s1")

    def test_too_many_requests_get_429_before_chat_runs(self):
        self.log_in("busy")
        limit = {"CHAT_RATE_LIMIT_PER_MINUTE": "1"}
        for path in PATHS:
            with (
                self.subTest(path=path),
                patch.dict(os.environ, limit),
                patch.object(main, "chat_rate_limiter", RateLimiter()),
            ):
                self.assertEqual(self.post(path).status_code, 200)
                finished = len(self.graph.calls)
                response = self.post(path)
                self.assertEqual(response.status_code, 429)
                self.assertIn("Retry-After", response.headers)
                self.assertEqual(len(self.graph.calls), finished)

    def test_conversation_is_marked_in_use_while_chat_runs(self):
        self.log_in("verified")
        acquired = []

        def run(state, _config):
            with purging("verified:s1") as result:
                acquired.append(result)
            return {**state, "messages": [AIMessage(content="네")], "status": "done"}

        with patch.object(self.graph, "_run", run):
            for path in PATHS:
                self.assertEqual(self.post(path).status_code, 200)
        self.assertEqual(acquired, [False, False])

    def test_disconnected_stream_releases_conversation(self):
        in_use_when_graph_stopped = []

        async def events(*_args, **_kwargs):
            try:
                yield {"event": "on_chain_start", "name": "supervisor_node"}
                yield {}
            finally:
                with purging("u:s") as acquired:
                    in_use_when_graph_stopped.append(not acquired)

        async def disconnect_midway():
            payload = main.ChatRequest(user_id="u", session_id="s", message="안녕")
            response = await main.chat_stream(payload)
            stream: Any = response.body_iterator
            await anext(stream)
            with purging("u:s") as during:
                self.assertFalse(during)
            await stream.aclose()
            with purging("u:s") as after:
                self.assertTrue(after)

        with patch.object(self.graph, "astream_events", events):
            asyncio.run(disconnect_midway())
        self.assertEqual(in_use_when_graph_stopped, [True])

    def test_disabled_auth_uses_body_user_or_anonymous(self):
        self.log_in(None)
        for body, expected in (({"user_id": "bench"}, "bench"), ({}, "anonymous")):
            with self.subTest(expected=expected):
                self.assertEqual(self.post("/chat", **body).status_code, 200)
                self.assertEqual(self.graph.calls[-1][0]["user_id"], expected)

    def test_internal_error_text_is_not_returned(self):
        self.log_in("verified")
        self.graph.error = RuntimeError("postgres://internal-host failed")
        with self.assertLogs("app.api.main", level="ERROR"):
            chat, stream = (self.post(path) for path in PATHS)
        self.assertEqual(chat.status_code, 500)
        self.assertNotIn("internal-host", chat.text)
        self.assertIn('"type": "error"', stream.text)
        self.assertNotIn("internal-host", stream.text)

    def test_health_needs_no_login(self):
        self.assertEqual(self.client.get("/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()
