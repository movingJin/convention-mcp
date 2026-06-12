"""런타임 설정 — 환경변수에서 로드.

폐쇄망 내부용. 사용자 인증(API 키)·DB 없이, docs/ 디렉터리의 .md 문서들을
스캔해 MCP tool 로 노출한다. 접근 통제는 네트워크/방화벽 계층에 위임한다.
"""
from __future__ import annotations

import os
from pathlib import Path

# 프로젝트 루트(= backend/ 의 상위)의 docs/ 를 문서 디렉터리로 사용.
_DEFAULT_DOCS = Path(__file__).resolve().parents[2] / "docs"


class Settings:
    # 노출할 .md 문서들이 들어 있는 디렉터리
    docs_dir: Path = Path(os.getenv("DOCS_DIR", str(_DEFAULT_DOCS)))

    # admin 프론트엔드에서의 업로드/편집/삭제 허용 여부.
    # 운영 중 문서를 고정하고 싶으면 0 으로 두면 읽기 전용이 된다.
    admin_write: bool = os.getenv("ADMIN_WRITE", "1").strip() not in ("", "0", "false", "False")

    # CORS 허용 오리진 (admin 프론트엔드용)
    cors_origins: list[str] = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
    ]

    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8765"))


settings = Settings()
