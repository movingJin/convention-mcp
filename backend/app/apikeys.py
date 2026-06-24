"""MCP 사용자용 API 키 저장소 — 파일 기반(DB 불필요).

- 키는 `cmk_` 접두사 + 고엔트로피 난수. 발급 시 1회만 전체 값을 보여주고,
  파일에는 SHA-256 해시만 저장한다(평문 미보관).
- 관리화면(로그인 후)에서 발급/활성·비활성/삭제한다.
- /mcp 요청 시 Authorization: Bearer <key> 또는 X-API-Key 로 검증한다.

저장 위치: DATA_DIR/api_keys.json (docs/ 와 같은 파일 기반 철학).
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time

from .config import settings

_KEY_PREFIX = "cmk_"


def _path():
    return settings.data_dir / "api_keys.json"


def _hash(raw: str) -> str:
    # API 키는 고엔트로피 난수라 느린 KDF 가 불필요 — SHA-256 으로 충분.
    return hashlib.sha256(raw.encode()).hexdigest()


def _load() -> list[dict]:
    p = _path()
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save(items: list[dict]) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _public(item: dict) -> dict:
    """해시를 제외한, 화면에 노출 가능한 메타."""
    return {
        "id": item["id"],
        "name": item.get("name", ""),
        "prefix": item.get("prefix", ""),
        "enabled": item.get("enabled", True),
        "created_at": item.get("created_at", 0),
    }


# ── 조회 / 발급 / 변경 / 삭제 ─────────────────────────────────────────────
def list_keys() -> list[dict]:
    return [_public(i) for i in _load()]


def create_key(name: str) -> dict:
    """새 키를 발급한다. 반환값의 `key` 는 이때만 볼 수 있는 전체 값."""
    raw = _KEY_PREFIX + secrets.token_urlsafe(24)
    item = {
        "id": secrets.token_hex(6),
        "name": (name or "").strip() or "unnamed",
        "prefix": raw[:12],            # 식별용 앞부분만 보관(예: cmk_AbCd123)
        "hash": _hash(raw),
        "enabled": True,
        "created_at": int(time.time()),
    }
    items = _load()
    items.append(item)
    _save(items)
    return {**_public(item), "key": raw}


def set_enabled(key_id: str, enabled: bool) -> dict | None:
    items = _load()
    for it in items:
        if it["id"] == key_id:
            it["enabled"] = bool(enabled)
            _save(items)
            return _public(it)
    return None


def delete_key(key_id: str) -> bool:
    items = _load()
    remaining = [i for i in items if i["id"] != key_id]
    if len(remaining) == len(items):
        return False
    _save(remaining)
    return True


# ── 검증 ──────────────────────────────────────────────────────────────────
def verify(presented: str | None) -> bool:
    """제시된 키가 활성 키 중 하나와 일치하면 True."""
    if not presented:
        return False
    h = _hash(presented)
    for it in _load():
        if it.get("enabled", True) and hmac_equal(h, it.get("hash", "")):
            return True
    return False


def hmac_equal(a: str, b: str) -> bool:
    import hmac as _h
    return _h.compare_digest(a, b)
