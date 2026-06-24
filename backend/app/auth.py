"""관리자 인증 — 비밀번호 로그인 + 서명 토큰(JWT 형식).

외부 의존성 없이 표준 라이브러리(hmac/hashlib/base64)로 구현한다.
- 로그인: ADMIN_PASSWORD 와 일치하면 만료시간이 있는 서명 토큰을 발급.
- 이후 요청: Authorization: Bearer <token> 으로 검증. 토큰은 stateless(세션 DB 불필요).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from .config import settings


# ── base64url 헬퍼 ────────────────────────────────────────────────────────
def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ── 토큰 발급 / 검증 ──────────────────────────────────────────────────────
def make_token(sub: str = "admin") -> str:
    """sub 와 만료시간(exp)을 담은 HMAC-SHA256 서명 토큰을 만든다."""
    payload = {"sub": sub, "exp": int(time.time()) + settings.token_ttl}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64e(hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_token(token: str | None) -> dict | None:
    """유효하면 payload(dict)를, 위조·만료면 None 을 반환한다."""
    if not token:
        return None
    try:
        body, sig = token.split(".", 1)
    except ValueError:
        return None
    expected = _b64e(hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64d(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


# ── 비밀번호 확인 ─────────────────────────────────────────────────────────
def check_password(password: str) -> bool:
    """입력 비밀번호가 ADMIN_PASSWORD 와 일치하는지(타이밍 안전 비교)."""
    if not settings.admin_password:
        return False
    return hmac.compare_digest(password or "", settings.admin_password)


# ── 요청에서 Bearer 토큰 추출 ─────────────────────────────────────────────
def bearer_from_header(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None
