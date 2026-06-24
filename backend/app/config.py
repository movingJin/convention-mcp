"""런타임 설정 — 환경변수에서 로드.

공용망 배포 대비 보안 옵션 포함:
- MCP_AUTH: /mcp 를 API 키로 보호(소비측 Claude 가 헤더로 키 제시).
- ADMIN_PASSWORD: 관리 콘솔 로그인 비밀번호.
- SECRET_KEY: 관리자 로그인 토큰 서명용.
API 키는 DATA_DIR/api_keys.json 에, 문서는 docs/ 에 둔다(DB 불필요).
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

_BACKEND_DIR = Path(__file__).resolve().parents[1]          # backend/
_DEFAULT_DOCS = _BACKEND_DIR.parent / "docs"                # 프로젝트 루트의 docs/
_ENV_FILE = _BACKEND_DIR / ".env"

load_dotenv(_ENV_FILE)

def _bool(name: str, default: str = "1") -> bool:
    return os.getenv(name, default).strip() not in ("", "0", "false", "False")


class Settings:
    # 노출할 .md 문서들이 들어 있는 디렉터리
    docs_dir: Path = Path(os.getenv("DOCS_DIR", str(_DEFAULT_DOCS)))

    # api_keys.json 등 런타임 데이터 저장 디렉터리 (도커에서는 볼륨으로 마운트)
    data_dir: Path = Path(os.getenv("DATA_DIR", str(_BACKEND_DIR / "data")))

    # admin 프론트엔드에서의 업로드/편집/삭제 허용 여부 (0=읽기전용)
    admin_write: bool = _bool("ADMIN_WRITE", "1")

    # ── 보안 ──────────────────────────────────────────────────────────────
    # /mcp 를 API 키로 보호할지 여부. 0 으로 두면 폐쇄망처럼 무인증 개방.
    mcp_auth: bool = _bool("MCP_AUTH", "1")

    # 관리 콘솔 로그인 비밀번호. 비우면 로그인 불가(콘솔 잠금).
    admin_password: str = os.getenv("ADMIN_PASSWORD", "admin")

    # 로그인 토큰 서명 키. 미설정 시 임의 생성(재시작 시 토큰 무효화 → 운영에선 반드시 지정).
    secret_key: str = os.getenv("SECRET_KEY", "") or secrets.token_urlsafe(32)

    # 로그인 토큰 유효시간(초). 기본 12시간.
    token_ttl: int = int(os.getenv("TOKEN_TTL", str(12 * 3600)))

    # /mcp DNS 리바인딩 보호용 허용 Host 목록(콤마). 예: "mcp.example.com,10.0.12.34:*".
    # 비우면 보호를 끄고 API 키 인증 + 네트워크 계층에 위임(프록시 뒤 임의 호스트 허용).
    mcp_allowed_hosts: list[str] = [
        h.strip() for h in os.getenv("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()
    ]

    # CORS 허용 오리진 (admin 프론트엔드용)
    cors_origins: list[str] = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
    ]

    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8765"))


settings = Settings()
