"""Supabase 액세스 토큰 검증과 오류 응답의 내부 정보 비노출 (LLM·네트워크 없이 가짜 그래프로 확인)."""

import json
import os
import sys
import threading
import time
import unittest
from http.client import IncompleteRead
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

from FastAPI import auth, main  # noqa: E402

URL = "https://project.supabase.test"
SECRET = "test-only-secret-that-is-long-enough-for-hs256"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())
VICTIM = "victim-id"
USER = "user-from-token"
UNSET = {
    "SUPABASE_URL": "",
    "NEXT_PUBLIC_SUPABASE_URL": "",
    "SUPABASE_JWT_SECRET": "",
    "AUTH_DISABLED": "",
}


def make_token(key=KEY, alg="ES256", kid="k1", **overrides) -> str:
    claims = {
        "sub": USER,
        "aud": "authenticated",
        "iss": f"{URL}/auth/v1",
        "exp": int(time.time()) + 600,
        **overrides,
    }
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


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


class AuthTestCase(unittest.TestCase):
    env: dict[str, str] = {"SUPABASE_URL": URL}

    def setUp(self):
        self.graph = FakeGraph()
        jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(KEY.public_key()))
        self.jwks = {"keys": [{**jwk, "kid": "k1", "alg": "ES256", "use": "sig"}]}
        auth._key_store.cache_clear()
        self.addCleanup(auth._key_store.cache_clear)
        for patcher in (
            patch.dict(os.environ, {**UNSET, **self.env}),
            patch.object(main, "graph", self.graph),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        fetch = patch.object(jwt.PyJWKClient, "fetch_data", return_value=self.jwks)
        self.fetch_mock = fetch.start()
        self.addCleanup(fetch.stop)
        # with 문을 쓰지 않으므로 lifespan(실제 그래프 생성)은 돌지 않는다
        self.client = TestClient(main.app)

    def post(self, token: str | None = None, path: str = "/chat", **body):
        headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
        return self.client.post(
            path, json={"session_id": "s1", "message": "안녕", **body}, headers=headers
        )

    def assert_rejected(self, token, status=401):
        for path in ("/chat", "/chat/stream"):
            with self.subTest(path=path):
                self.assertEqual(self.post(token, path).status_code, status)
        self.assertEqual(self.graph.calls, [])


class AsymmetricTokenTest(AuthTestCase):
    def test_valid_token_uses_token_user_not_body_user(self):
        for path in ("/chat", "/chat/stream"):
            with self.subTest(path=path):
                response = self.post(make_token(), path, user_id=VICTIM)
                self.assertEqual(response.status_code, 200)
                state, config = self.graph.calls[-1]
                self.assertEqual(state["user_id"], USER)
                self.assertEqual(config["configurable"]["thread_id"], f"{USER}:s1")

    def test_missing_token_returns_401(self):
        self.assert_rejected(None)
        self.assertEqual(self.post().headers["www-authenticate"], "Bearer")

    def test_invalid_tokens_return_401(self):
        cases = {
            "garbage": "not-a-jwt",
            "expired": make_token(exp=int(time.time()) - 3600),
            "no_exp": make_token(exp=None),
            "wrong_signature": make_token(key=OTHER_KEY),
            "wrong_audience": make_token(aud="other"),
            "anon_key_without_audience": make_token(aud=None),
            "other_project": make_token(iss="https://other.supabase.test/auth/v1"),
            "no_subject": make_token(sub=None),
            "empty_subject": make_token(sub=""),
            "alg_none": make_token(key=None, alg="none"),
            "hs256_without_secret_configured": make_token(key=SECRET, alg="HS256"),
        }
        for name, token in cases.items():
            with self.subTest(case=name):
                self.assert_rejected(token)

    def test_jwks_fetch_failure_returns_503(self):
        for error in (
            jwt.PyJWKClientConnectionError("connect to internal-host failed"),
            ConnectionResetError("internal-host"),
            ValueError("internal-host sent no JSON"),
            IncompleteRead(b"internal-host"),
        ):
            with self.subTest(error=type(error).__name__):
                auth._key_store.cache_clear()
                self.fetch_mock.side_effect = error
                with self.assertLogs("FastAPI.auth", level="ERROR"):
                    response = self.post(make_token())
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("internal-host", response.text)

    def test_unknown_kid_does_not_refetch_keys_every_request(self):
        self.assertEqual(self.post(make_token()).status_code, 200)
        for number in range(5):
            token = make_token(key=OTHER_KEY, kid=f"forged-{number}")
            self.assertEqual(self.post(token).status_code, 401)
        self.assertEqual(self.fetch_mock.call_count, 1)

    def test_failed_fetch_is_not_retried_every_request(self):
        self.fetch_mock.side_effect = jwt.PyJWKClientConnectionError("down")
        with self.assertLogs("FastAPI.auth", level="ERROR"):
            for _ in range(3):
                self.assertEqual(self.post(make_token()).status_code, 503)
        self.assertEqual(self.fetch_mock.call_count, 1)

    def test_known_key_does_not_wait_for_running_fetch(self):
        store = auth._KeyStore("https://project.supabase.test/jwks")
        known = store.get("k1")
        started, release = threading.Event(), threading.Event()

        def slow_fetch():
            started.set()
            release.wait(5)
            return self.jwks

        self.fetch_mock.side_effect = slow_fetch
        with patch.object(auth, "_JWKS_MIN_INTERVAL_SECONDS", -1):
            fetching = threading.Thread(target=store.get, args=("forged",))
            fetching.start()
            try:
                self.assertTrue(started.wait(5))
                self.assertIs(store.get("k1"), known)
                with patch.object(auth, "_JWKS_TTL_SECONDS", -1):
                    self.assertIs(store.get("k1"), known)
                self.assertTrue(fetching.is_alive())
            finally:
                release.set()
                fetching.join()

    def test_rotated_key_is_loaded_after_minimum_interval(self):
        self.assertEqual(self.post(make_token()).status_code, 200)
        rotated = {**self.jwks["keys"][0], "kid": "k2"}
        self.fetch_mock.return_value = {"keys": [rotated]}
        with patch.object(auth, "_JWKS_MIN_INTERVAL_SECONDS", -1):
            self.assertEqual(self.post(make_token(kid="k2")).status_code, 200)

    def test_known_key_survives_failed_refetch(self):
        self.assertEqual(self.post(make_token()).status_code, 200)
        self.fetch_mock.side_effect = jwt.PyJWKClientConnectionError("down")
        with (
            patch.object(auth, "_JWKS_MIN_INTERVAL_SECONDS", -1),
            patch.object(auth, "_JWKS_TTL_SECONDS", -1),
            self.assertLogs("FastAPI.auth", level="ERROR"),
        ):
            self.assertEqual(self.post(make_token()).status_code, 200)

    def test_empty_jwks_is_reported_as_server_problem(self):
        self.fetch_mock.return_value = {"keys": []}
        with self.assertLogs("FastAPI.auth", level="ERROR"):
            self.assert_rejected(make_token(), status=503)

    def test_health_needs_no_token(self):
        self.assertEqual(self.client.get("/health").status_code, 200)


class LegacySecretTokenTest(AuthTestCase):
    env = {"SUPABASE_URL": URL, "SUPABASE_JWT_SECRET": SECRET}

    def test_hs256_token_signed_with_secret_is_accepted(self):
        self.assertEqual(
            self.post(make_token(key=SECRET, alg="HS256")).status_code, 200
        )

    def test_hs256_token_signed_with_other_secret_returns_401(self):
        self.assert_rejected(make_token(key="x" * 40, alg="HS256"))

    def test_es256_token_is_still_accepted(self):
        self.assertEqual(self.post(make_token()).status_code, 200)


class UnconfiguredTest(AuthTestCase):
    env: dict[str, str] = {}

    def test_missing_configuration_rejects_requests(self):
        with self.assertLogs("FastAPI.auth", level="ERROR"):
            self.assert_rejected(make_token(), status=503)


class AuthDisabledTest(AuthTestCase):
    env = {"AUTH_DISABLED": "1"}

    def test_disabled_auth_uses_body_user(self):
        self.assertEqual(self.post(user_id="benchmark").status_code, 200)
        self.assertEqual(self.graph.calls[-1][0]["user_id"], "benchmark")

    def test_disabled_auth_without_body_user_is_anonymous(self):
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.graph.calls[-1][0]["user_id"], "anonymous")

    def test_disabled_auth_logs_warning(self):
        with self.assertLogs("FastAPI.auth", level="WARNING"):
            auth.warn_if_auth_disabled()


class ErrorDetailTest(AuthTestCase):
    def test_internal_error_text_is_not_returned(self):
        self.graph.error = RuntimeError("postgres://internal-host failed")
        with self.assertLogs("FastAPI.main", level="ERROR"):
            chat = self.post(make_token())
            stream = self.post(make_token(), "/chat/stream")
        self.assertEqual(chat.status_code, 500)
        self.assertNotIn("internal-host", chat.text)
        self.assertIn('"type": "error"', stream.text)
        self.assertNotIn("internal-host", stream.text)


if __name__ == "__main__":
    unittest.main()
