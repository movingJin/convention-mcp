"""docs/ 디렉터리의 .md 문서 레지스트리.

- 각 문서는 상단 YAML 풍 frontmatter(메타) + 마크다운 본문으로 구성.
- 외부 의존성 없이 frontmatter 를 직접 파싱한다(폐쇄망에서 패키지 설치 불필요).
- 기동 시 / reload 시 디렉터리를 스캔해 메모리 카탈로그를 만든다.
- 검색/섹션 파싱은 본문(body)을 대상으로 한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import settings

# 허용 문서 종류
DOC_TYPES = ("guide", "skill")
_SLUG_RE = re.compile(r"[^a-z0-9가-힣]+")


# ── 데이터 모델 ──────────────────────────────────────────────────────────
@dataclass
class Document:
    id: str
    title: str
    description: str
    type: str                       # "guide" | "skill"
    tags: list[str]
    enabled: bool
    body: str                       # frontmatter 제거된 본문
    path: Path
    updated_at: float               # mtime (epoch)

    def meta(self) -> dict:
        """카탈로그/REST 용 메타(본문 제외)."""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "type": self.type,
            "tags": self.tags,
            "enabled": self.enabled,
            "updated_at": self.updated_at,
        }


@dataclass
class _Section:
    title: str
    level: int
    body: str


# ── frontmatter 파싱/조립 ────────────────────────────────────────────────
def parse_frontmatter(text: str) -> tuple[dict, str]:
    """선두의 `---...---` 블록을 메타 dict 로, 나머지를 본문으로 분리.

    지원: key: value (문자열/불리언), 리스트(`[a, b]` 또는 `a, b`).
    frontmatter 가 없으면 ({}, 원문) 반환.
    """
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text

    meta: dict = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            continue
        key, raw = m.group(1).strip(), m.group(2).strip()
        meta[key] = _coerce(key, raw)

    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return meta, body


def _coerce(key: str, raw: str):
    if key == "tags":
        return _parse_list(raw)
    low = raw.lower()
    if low in ("true", "false"):
        return low == "true"
    return _unquote(raw)


def _parse_list(raw: str) -> list[str]:
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [_unquote(t.strip()) for t in raw.split(",") if t.strip()]


def _unquote(s: str) -> str:
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def compose(meta: dict, body: str) -> str:
    """메타 + 본문 → frontmatter 가 붙은 .md 텍스트."""
    tags = meta.get("tags") or []
    tags_str = "[" + ", ".join(tags) + "]"
    lines = [
        "---",
        f"id: {meta['id']}",
        f"title: {meta.get('title', '')}",
        f"description: {meta.get('description', '')}",
        f"type: {meta.get('type', 'guide')}",
        f"tags: {tags_str}",
        f"enabled: {'true' if meta.get('enabled', True) else 'false'}",
        "---",
        "",
    ]
    return "\n".join(lines) + "\n" + body.lstrip("\n").rstrip() + "\n"


def slugify(s: str) -> str:
    return _SLUG_RE.sub("-", s.strip().lower()).strip("-") or "doc"


# ── 스캔 / 캐시 ──────────────────────────────────────────────────────────
_cache: dict[str, Document] = {}
_loaded = False


def _load_file(path: Path) -> Document | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    meta, body = parse_frontmatter(text)
    doc_id = str(meta.get("id") or path.stem).strip()
    doc_type = meta.get("type", "guide")
    if doc_type not in DOC_TYPES:
        doc_type = "guide"
    return Document(
        id=doc_id,
        title=str(meta.get("title") or doc_id),
        description=str(meta.get("description") or ""),
        type=doc_type,
        tags=list(meta.get("tags") or []),
        enabled=bool(meta.get("enabled", True)),
        body=body,
        path=path,
        updated_at=path.stat().st_mtime,
    )


def reload() -> int:
    """docs/ 를 다시 스캔. 등록된 문서 수 반환."""
    global _cache, _loaded
    docs: dict[str, Document] = {}
    if settings.docs_dir.exists():
        for path in sorted(settings.docs_dir.glob("*.md")):
            doc = _load_file(path)
            if doc is not None:
                docs[doc.id] = doc
    _cache = docs
    _loaded = True
    return len(docs)


def _ensure() -> None:
    if not _loaded:
        reload()


# ── 조회 ────────────────────────────────────────────────────────────────
def all_documents(include_disabled: bool = False) -> list[Document]:
    _ensure()
    docs = sorted(_cache.values(), key=lambda d: (d.type, d.title))
    return docs if include_disabled else [d for d in docs if d.enabled]


def get(doc_id: str) -> Document | None:
    _ensure()
    return _cache.get(doc_id)


def catalog(include_disabled: bool = False) -> list[dict]:
    return [d.meta() for d in all_documents(include_disabled)]


# ── 섹션 파싱 / 검색 ─────────────────────────────────────────────────────
def _split_sections(text: str) -> list[_Section]:
    sections: list[_Section] = []
    cur_title: str | None = None
    cur_level = 0
    buf: list[str] = []

    def flush() -> None:
        if cur_title is not None:
            sections.append(_Section(cur_title, cur_level, "\n".join(buf).strip()))

    for line in text.splitlines():
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            flush()
            cur_level = len(m.group(1))
            cur_title = m.group(2).strip()
            buf = [line]
        else:
            buf.append(line)
    flush()
    return sections


def sections(doc_id: str) -> list[str]:
    doc = get(doc_id)
    if doc is None:
        return []
    return [s.title for s in _split_sections(doc.body)]


def search(query: str, doc_id: str | None = None, max_results: int = 5) -> str:
    """질의어가 포함된 섹션을 점수순으로 반환. doc_id 생략 시 전체 문서 대상."""
    _ensure()
    if doc_id is not None:
        doc = get(doc_id)
        if doc is None:
            return f"[알 수 없는 doc_id: {doc_id}. list_guides 로 id 를 확인하세요.]"
        targets = [doc]
    else:
        targets = [d for d in all_documents() if d.enabled]

    terms = [t for t in re.split(r"\s+", query.strip()) if t]
    if not terms:
        return "[검색어가 비어 있습니다.]"

    scored: list[tuple[int, str, _Section]] = []
    for doc in targets:
        for sec in _split_sections(doc.body):
            hay = sec.body.lower()
            score = sum(hay.count(t.lower()) for t in terms)
            if score > 0:
                scored.append((score, doc.title, sec))

    if not scored:
        scope = f"'{doc_id}' 문서" if doc_id else "전체 문서"
        return f"['{query}' 와 일치하는 섹션이 {scope}에 없습니다.]"

    scored.sort(key=lambda x: x[0], reverse=True)
    chunks = [f"[{title}]\n\n{sec.body}" for _, title, sec in scored[:max_results]]
    return "\n\n---\n\n".join(chunks)


# ── 쓰기 (admin 전용) ────────────────────────────────────────────────────
class RegistryError(Exception):
    pass


def _path_for(doc_id: str) -> Path:
    return settings.docs_dir / f"{doc_id}.md"


def create(meta: dict, body: str) -> Document:
    if not settings.admin_write:
        raise RegistryError("쓰기가 비활성화되어 있습니다 (ADMIN_WRITE=0).")
    doc_id = slugify(str(meta.get("id") or meta.get("title") or ""))
    if not doc_id:
        raise RegistryError("id 또는 title 이 필요합니다.")
    meta = {**meta, "id": doc_id}
    path = _path_for(doc_id)
    if path.exists():
        raise RegistryError(f"이미 존재하는 id: {doc_id}")
    settings.docs_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(compose(meta, body), encoding="utf-8")
    reload()
    doc = get(doc_id)
    assert doc is not None
    return doc


def update(doc_id: str, meta: dict, body: str) -> Document:
    if not settings.admin_write:
        raise RegistryError("쓰기가 비활성화되어 있습니다 (ADMIN_WRITE=0).")
    existing = get(doc_id)
    if existing is None:
        raise RegistryError(f"알 수 없는 doc_id: {doc_id}")
    merged = {**existing.meta(), **meta, "id": doc_id}
    existing.path.write_text(compose(merged, body), encoding="utf-8")
    reload()
    doc = get(doc_id)
    assert doc is not None
    return doc


def delete(doc_id: str) -> None:
    if not settings.admin_write:
        raise RegistryError("쓰기가 비활성화되어 있습니다 (ADMIN_WRITE=0).")
    doc = get(doc_id)
    if doc is None:
        raise RegistryError(f"알 수 없는 doc_id: {doc_id}")
    doc.path.unlink(missing_ok=True)
    reload()
