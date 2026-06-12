"""FastAPI 진입점.

- /mcp        : MCP Streamable HTTP 엔드포인트 (Claude 가 연결)
- /api/*      : admin 콘솔용 REST (문서 목록/조회/업로드/수정/삭제/리로드)

폐쇄망 내부용. 사용자 인증(API 키)은 두지 않는다 — 접근 통제는 네트워크 계층에 위임.
admin 쓰기(업로드/수정/삭제)는 ADMIN_WRITE 로 끌 수 있다.
"""
from __future__ import annotations

import contextlib
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import registry
from .config import settings
from .mcp_server import mcp


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    registry.reload()                       # 기동 시 docs/ 스캔
    async with mcp.session_manager.run():   # FastMCP streamable-http 세션 매니저 구동
        yield


# OpenAPI 태그 — Swagger 에서 엔드포인트를 그룹화하고 그룹별 설명을 단다.
TAGS = [
    {"name": "system", "description": "서버 상태·문서 재스캔 등 운영 점검용."},
    {"name": "documents", "description": "docs/ 의 .md 문서 조회·등록·수정·삭제·다운로드."},
    {"name": "tools", "description": "MCP tool 동작을 콘솔에서 미리 확인(검색/미리보기)."},
]

app = FastAPI(
    title="Convention MCP — Admin API",
    version="0.2.0",
    lifespan=lifespan,
    description=(
        "개발 컨벤션·지침·스킬 문서(.md)를 MCP tool 로 노출하는 서버의 **운영 콘솔용 REST API**.\n\n"
        "이 OpenAPI 문서는 사람(운영자)·프론트엔드 콘솔용이다. "
        "**소비 프로젝트의 Claude 는 이 REST 가 아니라 `/mcp` 의 MCP tool 을 사용한다** "
        "(tool 설명은 MCP 스키마에 별도로 존재). 폐쇄망 내부용이라 사용자 인증은 두지 않으며, "
        "쓰기(등록/수정/삭제)는 환경변수 `ADMIN_WRITE` 로 끌 수 있다."
    ),
    openapi_tags=TAGS,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 요청 모델 ────────────────────────────────────────────────────────────
class DocIn(BaseModel):
    """문서 등록(POST)·수정(PUT) 요청 본문. 서버가 frontmatter + 본문으로 조립해 .md 로 저장한다."""

    id: str | None = Field(
        None,
        description="문서 식별자 = 저장 파일명(`{id}.md`) = MCP `doc_id`. "
                    "생략 시 title 을 slug 화해 생성. 수정(PUT)에서는 경로의 id 가 우선하며 본문 id 는 무시된다.",
        examples=["commit-message"],
    )
    title: str = Field("", description="사람이 읽는 제목. 콘솔 목록과 list_guides 카탈로그에 노출.", examples=["커밋 메시지 작성 스킬"])
    description: str = Field(
        "",
        description="언제 보는 문서인지 한 줄 요약. **list_guides 로 노출되어 Claude 의 문서 선택 기준이 되는 핵심 필드.**",
        examples=["팀 표준 커밋 메시지 규칙. 커밋 생성 전에 참조."],
    )
    type: str = Field("guide", description="문서 종류. `guide`(지켜야 할 규칙) 또는 `skill`(수행 절차). 그 외 값은 guide 로 처리.", examples=["skill"])
    tags: list[str] = Field(default_factory=list, description="분류 태그. 콘솔 표시 및 검색 보조용.", examples=[["git", "commit"]])
    enabled: bool = Field(True, description="false 면 MCP tool 카탈로그에서 숨김(작성 중 문서 등). 콘솔에는 계속 보인다.")
    content: str = Field("", description="frontmatter 를 **제외한** 마크다운 본문. (frontmatter 는 위 메타 필드로 서버가 생성)")


class RawIn(BaseModel):
    """`/api/preview` 요청 본문. 업로드 직전 frontmatter 를 분리해 보기 위한 원문 그대로."""

    content: str = Field(
        ...,
        description="frontmatter 가 포함됐을 수도 있는 .md 원문 전체. 서버가 메타(frontmatter)와 본문으로 분리해 돌려준다.",
    )


def _meta(d: DocIn) -> dict:
    return {
        "id": d.id,
        "title": d.title,
        "description": d.description,
        "type": d.type,
        "tags": d.tags,
        "enabled": d.enabled,
    }


# ── admin REST ──────────────────────────────────────────────────────────
@app.get(
    "/api/health",
    tags=["system"],
    summary="서버 상태 점검",
    response_description="서버 상태와 docs/ 디렉터리·문서 수·쓰기 가능 여부",
)
async def health():
    """서버가 살아 있는지와 문서 디렉터리 상태를 반환한다.

    - `docs_dir` / `docs_dir_exists`: 문서 디렉터리 경로와 존재 여부
    - `doc_count` / `enabled_count`: 전체 / tool 에 노출되는(enabled) 문서 수
    - `admin_write`: 등록·수정·삭제 허용 여부(`ADMIN_WRITE`). false 면 읽기 전용
    """
    docs = registry.all_documents(include_disabled=True)
    return {
        "status": "ok",
        "docs_dir": str(settings.docs_dir),
        "docs_dir_exists": settings.docs_dir.exists(),
        "doc_count": len(docs),
        "enabled_count": sum(1 for d in docs if d.enabled),
        "admin_write": settings.admin_write,
    }


@app.get(
    "/api/docs",
    tags=["documents"],
    summary="문서 목록",
    response_description="문서 메타(본문 제외) 목록. 비활성 문서 포함",
)
async def list_docs():
    """등록된 모든 문서의 메타데이터 목록을 반환한다.

    운영 콘솔용이므로 `enabled=false`(tool 에서 숨겨진) 문서도 함께 보여준다.
    본문은 포함하지 않으며, 본문이 필요하면 `GET /api/docs/{doc_id}` 를 쓴다.
    """
    return {"docs": registry.catalog(include_disabled=True)}


@app.get(
    "/api/docs/{doc_id}",
    tags=["documents"],
    summary="문서 상세(본문·섹션 포함)",
    response_description="메타 + 본문(frontmatter 제외) + 섹션 제목 목록",
)
async def get_doc(doc_id: str):
    """단일 문서의 메타·본문·섹션 제목을 반환한다.

    `content` 는 frontmatter 를 제거한 마크다운 본문(콘솔 미리보기·편집용).
    존재하지 않는 id 면 404.
    """
    doc = registry.get(doc_id)
    if doc is None:
        raise HTTPException(404, f"알 수 없는 doc_id: {doc_id}")
    return {**doc.meta(), "content": doc.body, "sections": registry.sections(doc_id)}


@app.get(
    "/api/docs/{doc_id}/download",
    tags=["documents"],
    summary="문서 원문 다운로드",
    response_description="frontmatter 를 포함한 .md 원문 (attachment)",
)
async def download_doc(doc_id: str):
    """문서 원문(.md, frontmatter 포함)을 첨부파일로 내려준다.

    로컬에서 수정한 뒤 `재업로드`(`PUT /api/docs/{doc_id}`)로 되돌리는 왕복 작업에 쓴다.
    한글 id 도 받을 수 있도록 파일명을 RFC5987 로 인코딩한다.
    """
    doc = registry.get(doc_id)
    if doc is None:
        raise HTTPException(404, f"알 수 없는 doc_id: {doc_id}")
    text = doc.path.read_text(encoding="utf-8")
    fname = quote(f"{doc_id}.md")          # 한글 id 대비 RFC5987 인코딩
    return PlainTextResponse(
        text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"{doc_id}.md\"; filename*=UTF-8''{fname}"},
    )


@app.post(
    "/api/preview",
    tags=["tools"],
    summary="업로드 전 frontmatter 미리보기",
    response_description="분리된 메타(frontmatter)와 본문",
)
async def preview(raw: RawIn):
    """업로드/재업로드 직전, .md 원문에서 frontmatter 를 분리해 메타와 본문으로 나눠 반환한다.

    콘솔이 이 결과로 입력 폼을 자동으로 채운다. 저장은 하지 않는다(미리보기 전용).
    frontmatter 가 없으면 `meta` 는 빈 객체, `content` 는 원문 그대로.
    """
    meta, body = registry.parse_frontmatter(raw.content)
    return {"meta": meta, "content": body}


@app.post(
    "/api/docs",
    status_code=201,
    tags=["documents"],
    summary="문서 신규 등록",
    response_description="생성된 문서의 메타",
)
async def create_doc(d: DocIn):
    """새 문서를 `docs/{id}.md` 로 생성한다.

    서버가 메타(frontmatter) + 본문을 조립해 저장하고 레지스트리를 재스캔한다.
    같은 id 가 이미 있거나 `ADMIN_WRITE=0` 이면 400.
    """
    try:
        doc = registry.create(_meta(d), d.content)
    except registry.RegistryError as e:
        raise HTTPException(400, str(e))
    return doc.meta()


@app.put(
    "/api/docs/{doc_id}",
    tags=["documents"],
    summary="문서 수정(덮어쓰기)",
    response_description="수정된 문서의 메타",
)
async def update_doc(doc_id: str, d: DocIn):
    """기존 문서를 통째로 덮어쓴다(콘솔 편집 저장 / 로컬 수정본 재업로드).

    대상은 **경로의 `doc_id`** 로 고정되며 본문에 다른 id 가 와도 무시한다.
    없는 id 이거나 `ADMIN_WRITE=0` 이면 400.
    """
    try:
        doc = registry.update(doc_id, _meta(d), d.content)
    except registry.RegistryError as e:
        raise HTTPException(400, str(e))
    return doc.meta()


@app.delete(
    "/api/docs/{doc_id}",
    tags=["documents"],
    summary="문서 삭제",
    response_description="삭제된 문서 id",
)
async def delete_doc(doc_id: str):
    """문서 파일(`docs/{id}.md`)을 삭제하고 레지스트리를 재스캔한다.

    없는 id 이거나 `ADMIN_WRITE=0` 이면 400.
    """
    try:
        registry.delete(doc_id)
    except registry.RegistryError as e:
        raise HTTPException(400, str(e))
    return {"deleted": doc_id}


@app.get(
    "/api/search",
    tags=["tools"],
    summary="섹션 검색(MCP search_guide 미리보기)",
    response_description="질의어가 포함된 섹션들을 이어 붙인 텍스트",
)
async def search_docs(query: str, doc_id: str | None = None):
    """MCP `search_guide` 와 **동일한 결과**를 반환하는 콘솔 테스트용 엔드포인트.

    - `query`: 검색어(한국어 가능, 공백으로 여러 단어)
    - `doc_id`: 지정 시 그 문서 안에서만, 생략 시 enabled 문서 전체에서 검색
    """
    return {"result": registry.search(query, doc_id)}


@app.post(
    "/api/reload",
    tags=["system"],
    summary="문서 디렉터리 재스캔",
    response_description="재스캔 후 등록된 문서 수",
)
async def reload_docs():
    """`docs/` 를 다시 스캔해 메모리 카탈로그를 갱신한다.

    서버 밖에서(에디터·git pull 등) 파일을 직접 바꿨을 때 재시작 없이 반영하는 용도.
    """
    return {"doc_count": registry.reload()}


# ── MCP Streamable HTTP 마운트 ────────────────────────────────────────────
# /api/*, /docs 등이 먼저 매칭되고, 나머지를 이 마운트(/mcp)가 처리.
app.mount("/", mcp.streamable_http_app())
