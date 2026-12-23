"""Supabase 액세스 토큰 검증 (네트워크 없이 작은 테스트 앱으로 확인)."""

import json
import os
import sys
import threading
import time
import unittest
from http.client import IncompleteRead
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.api import auth  # noqa: E402

URL = "https://project.supabase.test"
SECRET = "test-only-secret-that-is-long-enough-for-hs256"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())
USER = "user-from-token"
NESTED = jwt.utils.base64url_encode(b"[" * 100_000).decode()
UNSET = {
    "SUPABASE_URL": "",
    "NEXT_PUBLIC_SUPABASE_URL": "",
    "SUPABASE_JWT_SECRET": "",
    "AUTH_DISABLED": "",
    "AUTH_DISABLED_LOCAL_ONLY": "",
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


app = FastAPI()


@app.get("/me")
def me(user_id: str | None = Depends(auth.get_verified_user_id)) -> dict:
    return {"user_id": user_id}


class AuthTestCase(unittest.TestCase):
    env: dict[str, str] = {"SUPABASE_URL": URL}

    def setUp(self):
        jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(KEY.public_key()))
        self.jwks = {"keys": [{**jwk, "kid": "k1", "alg": "ES256", "use": "sig"}]}
        auth._key_store.cache_clear()
        self.addCleanup(auth._key_store.cache_clear)
        env = patch.dict(os.environ, {**UNSET, **self.env})
        env.start()
        self.addCleanup(env.stop)
        fetch = patch.object(jwt.PyJWKClient, "fetch_data", return_value=self.jwks)
        self.fetch_mock = fetch.start()
        self.addCleanup(fetch.stop)
        self.client = TestClient(app)

    def request(self, token: str | None = None):
        headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
        return self.client.get("/me", headers=headers)

    def assert_rejected(self, token, status=401):
        self.assertEqual(self.request(token).status_code, status)


class AsymmetricTokenTest(AuthTestCase):
    def test_valid_token_returns_its_user(self):
        response = self.request(make_token())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user_id": USER})

    def test_missing_token_returns_401(self):
        self.assert_rejected(None)
        self.assertEqual(self.request().headers["www-authenticate"], "Bearer")

    def test_invalid_tokens_return_401(self):
        cases = {
            "garbage": "not-a-jwt",
            "deeply_nested_header": f"{NESTED}.e30.AA",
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
                with self.assertLogs("app.api.auth", level="ERROR"):
                    response = self.request(make_token())
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("internal-host", response.text)

    def test_unknown_kid_does_not_refetch_keys_every_request(self):
        self.assertEqual(self.request(make_token()).status_code, 200)
        for number in range(5):
            token = make_token(key=OTHER_KEY, kid=f"forged-{number}")
            self.assertEqual(self.request(token).status_code, 401)
        self.assertEqual(self.fetch_mock.call_count, 1)

    def test_failed_fetch_is_not_retried_every_request(self):
        self.fetch_mock.side_effect = jwt.PyJWKClientConnectionError("down")
        with self.assertLogs("app.api.auth", level="ERROR"):
            for _ in range(3):
                self.assertEqual(self.request(make_token()).status_code, 503)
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
        self.assertEqual(self.request(make_token()).status_code, 200)
        rotated = {**self.jwks["keys"][0], "kid": "k2"}
        self.fetch_mock.return_value = {"keys": [rotated]}
        with patch.object(auth, "_JWKS_MIN_INTERVAL_SECONDS", -1):
            self.assertEqual(self.request(make_token(kid="k2")).status_code, 200)

    def test_known_key_survives_failed_refetch(self):
        self.assertEqual(self.request(make_token()).status_code, 200)
        self.fetch_mock.side_effect = jwt.PyJWKClientConnectionError("down")
        with (
            patch.object(auth, "_JWKS_MIN_INTERVAL_SECONDS", -1),
            patch.object(auth, "_JWKS_TTL_SECONDS", -1),
            self.assertLogs("app.api.auth", level="ERROR"),
        ):
            self.assertEqual(self.request(make_token()).status_code, 200)

    def test_unknown_kid_during_outage_is_reported_as_server_problem(self):
        self.assertEqual(self.request(make_token()).status_code, 200)
        self.fetch_mock.side_effect = jwt.PyJWKClientConnectionError("down")
        with (
            patch.object(auth, "_JWKS_MIN_INTERVAL_SECONDS", -1),
            self.assertLogs("app.api.auth", level="ERROR"),
        ):
            self.assert_rejected(make_token(kid="rotated"), status=503)

    def test_empty_jwks_is_reported_as_server_problem(self):
        self.fetch_mock.return_value = {"keys": []}
        with self.assertLogs("app.api.auth", level="ERROR"):
            self.assert_rejected(make_token(), status=503)


class LegacySecretTokenTest(AuthTestCase):
    env = {"SUPABASE_URL": URL, "SUPABASE_JWT_SECRET": SECRET}

    def test_hs256_token_signed_with_secret_is_accepted(self):
        self.assertEqual(
            self.request(make_token(key=SECRET, alg="HS256")).status_code, 200
        )

    def test_hs256_token_signed_with_other_secret_returns_401(self):
        self.assert_rejected(make_token(key="x" * 40, alg="HS256"))

    def test_es256_token_is_still_accepted(self):
        self.assertEqual(self.request(make_token()).status_code, 200)


class FrontendUrlFallbackTest(AuthTestCase):
    env = {"NEXT_PUBLIC_SUPABASE_URL": f"{URL}/"}

    def test_frontend_url_with_trailing_slash_is_accepted(self):
        self.assertEqual(self.request(make_token()).status_code, 200)


class UnconfiguredTest(AuthTestCase):
    env: dict[str, str] = {}

    def test_missing_configuration_rejects_requests(self):
        with self.assertLogs("app.api.auth", level="ERROR"):
            self.assert_rejected(make_token(), status=503)


class AuthDisabledTest(AuthTestCase):
    env = {"AUTH_DISABLED": "1", "AUTH_DISABLED_LOCAL_ONLY": "1"}

    def test_disabled_auth_returns_no_user(self):
        response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user_id": None})

    def test_disabled_auth_logs_warning(self):
        with self.assertLogs("app.api.auth", level="WARNING"):
            auth.check_auth_disabled()


class AuthDisabledWithoutLocalFlagTest(AuthTestCase):
    env = {"SUPABASE_URL": URL, "AUTH_DISABLED": "1"}

    def test_startup_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "AUTH_DISABLED"):
            auth.check_auth_disabled()

    def test_requests_are_still_verified(self):
        self.assert_rejected(None)
        self.assertEqual(self.request(make_token()).json(), {"user_id": USER})


class AuthEnabledStartupTest(AuthTestCase):
    def test_startup_is_allowed_silently(self):
        with self.assertNoLogs("app.api.auth", level="WARNING"):
            auth.check_auth_disabled()


if __name__ == "__main__":
    unittest.main()
