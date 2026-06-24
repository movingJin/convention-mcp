"""FastMCP 서버 정의 — docs/ 의 .md 문서들을 범용(파라미터화) tool 로 노출.

설계(B안): 문서마다 전용 tool 을 만들지 않는다. 문서가 몇 개든 tool 수는 4개로 고정.
- list_guides()           : 어떤 문서가 있는지 카탈로그(id/제목/설명/종류/태그)
- get_guide(doc_id)       : 특정 문서 전문
- search_guide(query,...) : 질의어 포함 섹션 검색(특정 문서 또는 전체)
- list_sections(doc_id)   : 특정 문서의 섹션 제목 목록

원문 .md 는 이 서버에만 존재하고 소비측(다른 프로젝트)엔 배포되지 않는다.
Claude 는 보통 list_guides 로 먼저 카탈로그를 확인한 뒤 doc_id 를 골라 호출한다.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from . import registry
from .config import settings

# DNS 리바인딩 보호: FastMCP 는 host 기본값(127.0.0.1)이면 localhost 만 허용하므로
# 프록시(nginx) 뒤 실제 호스트에선 /mcp 가 421 로 막힌다. MCP_ALLOWED_HOSTS 가 있으면
# 그 호스트만 허용하고, 없으면 보호를 끄고 API 키 인증 + 네트워크 계층에 위임한다.
if settings.mcp_allowed_hosts:
    _security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=settings.mcp_allowed_hosts,
        allowed_origins=(
            [f"http://{h}" for h in settings.mcp_allowed_hosts]
            + [f"https://{h}" for h in settings.mcp_allowed_hosts]
        ),
    )
else:
    _security = TransportSecuritySettings(enable_dns_rebinding_protection=False)

# stateless_http=True: 세션 상태 없이 매 요청 독립 처리(수평 확장/마운트 단순).
# 루트("/")에 마운트하고 내부 경로 기본값("/mcp")을 쓰면 최종 엔드포인트가 정확히 /mcp.
mcp = FastMCP("convention-mcp", stateless_http=True, transport_security=_security)


@mcp.tool()
def list_guides() -> list[dict]:
    """등록된 모든 지침(guide)·스킬(skill) 문서의 카탈로그를 반환한다.

    각 항목: id, title, description, type("guide"|"skill"), tags.
    코드를 작성·리뷰·설계하거나 커밋·작업을 하기 전에 이 tool 을 먼저 호출해
    관련 문서가 있는지 확인하고, 필요한 문서의 id 를 get_guide/search_guide 에 넘긴다.
    """
    return registry.catalog()


@mcp.tool()
def get_guide(doc_id: str) -> str:
    """doc_id 문서의 전문을 반환한다. doc_id 는 list_guides 가 돌려준 id.

    해당 주제 작업을 시작하기 전에 호출해 규칙·컨벤션을 먼저 확인할 것.
    """
    doc = registry.get(doc_id)
    if doc is None or not doc.enabled:
        ids = ", ".join(d["id"] for d in registry.catalog()) or "(없음)"
        return f"[알 수 없는 doc_id: {doc_id}. 사용 가능한 id: {ids}. list_guides 로 확인하세요.]"
    return doc.body


@mcp.tool()
def search_guide(query: str, doc_id: str | None = None) -> str:
    """질의어(한국어 가능)가 포함된 섹션만 골라 반환한다.

    doc_id 를 주면 그 문서 안에서만, 생략하면 전체 문서에서 검색한다.
    예: query="JWT", query="커밋 규칙", query="환경변수".
    전체가 필요하면 get_guide(doc_id) 를 쓸 것.
    """
    return registry.search(query, doc_id)


@mcp.tool()
def list_sections(doc_id: str) -> list[str]:
    """doc_id 문서의 섹션 제목 목록을 반환한다(어떤 주제가 있는지 훑을 때)."""
    return registry.sections(doc_id)
