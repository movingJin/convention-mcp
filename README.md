# Convention MCP

개발 컨벤션·지침·스킬 문서(`.md`)를 **MCP tool 로 노출**하는 서버.
규칙 원문을 소비측 레포에 두지 않고, Claude 가 이 서버를 호출해 참조하게 한다.

**폐쇄망 내부용.** 사용자 인증(API 키)·DB 없이, `docs/` 디렉터리의 `.md` 파일을 스캔해
범용 tool 로 노출한다. 접근 통제는 네트워크/방화벽 계층에 위임한다.

> ⚠️ 기밀 보장 장치가 아니다 — tool 결과는 호출자 컨텍스트에 그대로 보인다.
> 목적은 "파일 형태의 손쉬운 복제 차단 + 중앙 관리"다.

## 구성

```
convention-mcp/
├── docs/                   ← 노출 대상 문서 (frontmatter + 마크다운). 파일 추가 = 등록
│   ├── development.md         (type: guide)
│   └── commit-message.md      (type: skill)
├── backend/                ← FastAPI + FastMCP (MCP /mcp + admin REST /api)
│   ├── app/
│   │   ├── main.py            FastAPI 진입점 (MCP 마운트 + admin REST)
│   │   ├── mcp_server.py      범용 MCP tool 4개
│   │   ├── registry.py        docs/ 스캔·frontmatter 파싱·검색·쓰기
│   │   └── config.py          환경변수 설정
│   ├── requirements.txt / setup.sh / run.sh / .env.example
├── frontend/               ← React(Vite) 운영 콘솔 (목록/미리보기/업로드/Tool 테스트)
└── .mcp.json.example       ← 소비측 프로젝트 연결 설정
```

## 문서 포맷 (frontmatter)

각 `.md` 상단에 메타데이터를 둔다. 파일을 `docs/` 에 넣으면 자동 등록된다.

```markdown
---
id: commit-message          # tool 의 doc_id (생략 시 파일명)
title: 커밋 메시지 작성 스킬
description: 언제 보는 문서인지 — Claude 의 문서 선택 기준이라 가장 중요
type: skill                 # guide | skill
tags: [git, commit]
enabled: true               # false 면 tool 에서 숨김
---

# 본문 (마크다운)
```

## 노출되는 MCP tool (파라미터화 / 문서 수와 무관하게 4개 고정)

| tool | 용도 |
|---|---|
| `list_guides()` | 등록 문서 카탈로그(id/title/description/type/tags) |
| `get_guide(doc_id)` | 해당 문서 전문 |
| `search_guide(query, doc_id=None)` | 질의어 포함 섹션 검색 (특정 문서 또는 전체) |
| `list_sections(doc_id)` | 섹션 제목 목록 |

Claude 는 보통 `list_guides` 로 카탈로그를 본 뒤 `doc_id` 를 골라 호출한다.

## 실행

### 1) 백엔드 (MCP 서버)
```bash
cd backend
./setup.sh          # 최초 1회: venv + 의존성
cp .env.example .env
./run.sh            # http://localhost:8765  (MCP: /mcp)
```

### 2) 프론트엔드 (운영 콘솔, 선택)
```bash
cd frontend
npm install
npm run dev         # http://localhost:5173  (/api → 8765 프록시)
```
콘솔에서 문서 목록·미리보기·업로드(드래그&드롭)·편집·삭제·Tool 테스트를 할 수 있다.
`ADMIN_WRITE=0` 으로 두면 읽기 전용이 된다.

## admin REST

| method | path | 용도 |
|---|---|---|
| GET | `/api/health` | 상태·문서 수 |
| GET | `/api/docs` | 문서 목록(비활성 포함) |
| GET | `/api/docs/{id}` | 메타 + 본문 + 섹션 |
| GET | `/api/docs/{id}/download` | 원문(.md, frontmatter 포함) 첨부 다운로드 |
| POST | `/api/docs` | 신규 등록 |
| PUT | `/api/docs/{id}` | 수정 |
| DELETE | `/api/docs/{id}` | 삭제 |
| POST | `/api/preview` | 업로드 전 frontmatter 분리 미리보기 |
| GET | `/api/search?query=&doc_id=` | search_guide 동일 결과(Tool 테스트용) |
| POST | `/api/reload` | docs/ 재스캔 |

## 다른 프로젝트에서 연동하기

규칙 파일을 복사하지 않는다. 소비 프로젝트가 할 일은 딱 두 가지 — **① MCP 서버 연결**, **② `CLAUDE.md` 지시문**.

### ① MCP 서버 연결 (`.mcp.json`)

소비 프로젝트 **루트**에 `.mcp.json` 을 둔다 (`.mcp.json.example` 참고):

```json
{
  "mcpServers": {
    "convention-mcp": { "type": "http", "url": "http://<서버호스트>:8765/mcp" }
  }
}
```

- `url` 은 폐쇄망에서 **MCP 서버가 떠 있는 실제 호스트**로. 예: `http://10.0.12.34:8765/mcp`.
  `localhost` 는 소비 프로젝트와 서버가 **같은 머신**일 때만 동작한다.
- 인증이 없으므로 헤더·토큰 설정은 불필요하다.
- 이 파일을 커밋하면 팀 전체가 같은 서버를 공유한다 (개인용이면 `.mcp.json` 을 `.gitignore` 에).

**연결 확인**: Claude Code 를 (재)시작한 뒤 `/mcp` 명령으로 `convention-mcp` 가 `connected` 인지,
tool 4개(`list_guides`/`get_guide`/`search_guide`/`list_sections`)가 보이는지 확인한다.

### ② `CLAUDE.md` 작성법

⚠️ **연결만으로는 부족하다.** Claude 는 tool 을 자동으로 호출하지 않으므로, 프로젝트 루트
`CLAUDE.md`(Claude Code 가 세션 시작 시 자동으로 읽는 지침 파일)에 **"언제 어떤 tool 을 호출하라"**
를 명시해야 실제로 규칙을 참조한다. 아래를 그대로 붙여 쓰면 된다:

```markdown
## 개발 규칙 (필수 — convention-mcp MCP)

이 프로젝트의 개발 컨벤션·지침·스킬은 `convention-mcp` MCP 서버에서 중앙 관리된다.
레포에 규칙 사본은 없다. 아래 상황에서는 **작업을 시작하기 전에 반드시** 해당 tool 을 호출해
규칙을 확인하고 그대로 따른다.

- 세션에서 코드/설계 작업을 처음 시작할 때 → `list_guides()` 로 어떤 문서가 있는지 먼저 확인
- 백엔드·프론트 코드 작성·수정·리뷰, 새 기능·모듈 설계, 환경변수·DB·인증·보안 작업 전
  → `get_guide("development")`
- git 커밋이나 커밋 메시지를 작성·제안하기 전 → `get_guide("commit-message")`
- 특정 주제만 필요하면 → `search_guide("키워드")` (전체) 또는 `search_guide("키워드", "development")` (특정 문서)

규칙과 충돌하는 코드는 작성하지 않는다.
새 패키지·라이브러리·의존성이 필요하면 임의로 추가하지 말고, development 가이드의
"의존성 추가 정책"에 따라 사용자에게 "관리자를 통한 의존성 반입이 필요합니다." 라고 안내한다.
```

작성 팁:
- **`doc_id` 를 알면 명시**하라(위 2·3번). `get_guide("development")` 처럼 바로 가져오면 `list_guides`
  왕복이 줄어 더 빠르고 토큰도 아낀다. 모르면 `list_guides()` 부터.
- 서버에 문서가 늘면 이 목록도 갱신한다. 또는 *"필요한 규칙은 `list_guides` 로 찾아 참조하라"* 는
  **일반 지시 한 줄**만 둬도 동작한다(정확도는 낮아짐).
- 트리거를 구체적으로 쓸수록(어떤 작업·키워드일 때) Claude 가 더 정확히 호출한다.

### 동작 확인

연결·지시가 잘 됐는지 보려면, 소비 프로젝트에서 Claude 에게 *"list_guides 호출해서 사용 가능한
개발 문서를 보여줘"* 라고 시켜본다. 카탈로그(id·description)가 돌아오면 연동 성공이다.
