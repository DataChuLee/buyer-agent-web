"""Supabase 액세스 토큰(JWT)을 검증해 사용자 ID를 얻는다.

환경변수
- SUPABASE_URL (없으면 NEXT_PUBLIC_SUPABASE_URL): 공개키(JWKS)와 발급자 확인에 쓴다. 필수.
- SUPABASE_JWT_SECRET: 아직 레거시 공유 비밀키(HS256)로 서명하는 프로젝트만 설정한다.
- AUTH_DISABLED=1 + AUTH_DISABLED_LOCAL_ONLY=1: 로컬 측정용. 검증 없이 요청 본문의 user_id를 쓴다.
  AUTH_DISABLED만 있으면 서버가 시작되지 않는다 (배포 환경에 잘못 들어간 경우를 막는다).
"""

import logging
import os
import threading
import time
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger(__name__)

_AUDIENCE = "authenticated"
_ASYMMETRIC_ALGORITHMS = ["ES256", "RS256"]
_CLOCK_SKEW_SECONDS = 10
_JWKS_TTL_SECONDS = 300
_JWKS_MIN_INTERVAL_SECONDS = 10

_bearer = HTTPBearer(auto_error=False)


class _KeysUnavailable(Exception):
    """공개키를 얻지 못했다. 토큰이 아니라 서버 쪽 문제다."""


class _KeyStore:
    """Supabase 공개키 캐시.

    PyJWKClient의 캐시는 모르는 kid마다 다시 조회하고 조회가 실패하면 비워진다. 그러면 로그인하지
    않은 사람이 가짜 kid로 조회를 계속 일으켜 정상 사용자까지 막을 수 있어, 조회 간격을 두고
    실패해도 받아 둔 키를 유지한다.
    """

    def __init__(self, url: str) -> None:
        self._client = jwt.PyJWKClient(url, cache_jwk_set=False, timeout=5)
        self._lock = threading.Lock()
        self._keys: dict[str | None, jwt.PyJWK] = {}
        self._loaded_at = float("-inf")
        self._tried_at = float("-inf")

    def get(self, kid: str | None) -> jwt.PyJWK | None:
        """kid에 맞는 키. 키 목록은 있는데 맞는 것이 없으면 None."""
        key = self._keys.get(kid)
        if key and time.monotonic() - self._loaded_at <= _JWKS_TTL_SECONDS:
            return key
        # 다른 요청이 조회하는 동안, 이미 아는 키는 기다리지 않고 쓴다.
        if not self._lock.acquire(blocking=key is None):
            return key
        try:
            now = time.monotonic()
            stale = now - self._loaded_at > _JWKS_TTL_SECONDS
            may_fetch = now - self._tried_at > _JWKS_MIN_INTERVAL_SECONDS
            if may_fetch and (stale or kid not in self._keys):
                self._tried_at = now
                self._fetch(now)
            key = self._keys.get(kid)
            # 마지막 조회가 실패했으면 새로 바뀐 키일 수 있어 토큰 탓(401)으로 단정하지 않는다.
            if key is None and self._loaded_at < self._tried_at:
                raise _KeysUnavailable
            return key
        finally:
            self._lock.release()

    def _fetch(self, now: float) -> None:
        try:
            keys = self._client.get_signing_keys()
        # 외부 응답이라 끊김·깨진 JSON 등 어떤 예외든 "키를 못 얻음"으로 다룬다.
        # 빈 목록이면 레거시 HS256 프로젝트일 수 있다 (모듈 설명의 비밀키 설정 필요).
        except Exception:
            logger.exception("failed to load Supabase JWKS")
            return
        self._keys = {key.key_id: key for key in keys}
        self._loaded_at = now


@lru_cache(maxsize=4)
def _key_store(url: str) -> _KeyStore:
    return _KeyStore(url)


def _is_on(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


def _auth_disabled() -> bool:
    return _is_on("AUTH_DISABLED") and _is_on("AUTH_DISABLED_LOCAL_ONLY")


def check_auth_disabled() -> None:
    """서버 시작 시 호출. AUTH_DISABLED가 배포 환경에 잘못 들어갔으면 시작을 막는다."""
    if not _is_on("AUTH_DISABLED"):
        return
    if not _auth_disabled():
        raise RuntimeError(
            "AUTH_DISABLED is set, refusing to start without login checks. "
            "Remove it, or also set AUTH_DISABLED_LOCAL_ONLY=1 on a local machine."
        )
    logger.warning("AUTH_DISABLED is set: chat API accepts any user_id (local only)")


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _verify(token: str, supabase_url: str) -> str:
    issuer = f"{supabase_url}/auth/v1"
    secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()
    header = jwt.get_unverified_header(token)
    key: jwt.PyJWK | str | None
    # 토큰 헤더의 alg는 어느 키로 확인할지 고르는 데만 쓴다. 키마다 허용 알고리즘을 고정해
    # 공개키를 HS256 비밀키로 속이는 공격을 막는다.
    if secret and header.get("alg") == "HS256":
        key, algorithms = secret, ["HS256"]
    else:
        key = _key_store(f"{issuer}/.well-known/jwks.json").get(header.get("kid"))
        algorithms = _ASYMMETRIC_ALGORITHMS
    if key is None:
        raise jwt.InvalidTokenError("unknown kid")
    claims = jwt.decode(
        token,
        key,
        algorithms=algorithms,
        audience=_AUDIENCE,
        issuer=issuer,
        leeway=_CLOCK_SKEW_SECONDS,
        options={"require": ["exp", "aud", "iss", "sub"]},
    )
    if not claims["sub"]:
        raise jwt.InvalidTokenError("empty sub")
    return claims["sub"]


# async가 아닌 def: 공개키를 받아 오는 동안(블로킹 I/O) 이벤트 루프를 막지 않게 스레드풀에서 돈다.
def get_verified_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str | None:
    """토큰의 사용자 ID를 돌려준다. AUTH_DISABLED일 때만 None."""
    if _auth_disabled():
        return None
    supabase_url = (
        (os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or "")
        .strip()
        .rstrip("/")
    )
    if not supabase_url:
        logger.error("SUPABASE_URL is not set; rejecting request")
        raise HTTPException(status_code=503, detail="Authentication is unavailable")
    if credentials is None:
        raise _unauthorized()
    try:
        return _verify(credentials.credentials, supabase_url)
    except _KeysUnavailable as exc:
        raise HTTPException(
            status_code=503, detail="Authentication is unavailable"
        ) from exc
    # RecursionError: 지나치게 깊은 JSON을 넣은 가짜 토큰
    except (jwt.PyJWTError, RecursionError) as exc:
        logger.info("rejected access token: %s", type(exc).__name__)
        raise _unauthorized() from exc
