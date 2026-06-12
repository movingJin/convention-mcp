---
id: commit-message
title: 커밋 메시지 작성 스킬
description: git 커밋을 만들거나 커밋 메시지를 작성·수정·제안하기 직전에 읽을 것. 팀 표준 커밋 형식(type/scope/제목/본문 규칙, Conventional Commits 변형)을 정의하며, 메시지에 시크릿을 넣지 않는 규칙을 포함한다.
type: skill
tags: [git, commit, convention]
enabled: true
---

# 커밋 메시지 작성 스킬

팀 공통 커밋 메시지 규칙. 커밋 생성 전에 이 규칙을 따른다.

## 형식

```
<type>(<scope>): <제목 — 50자 이내, 마침표 없음>

<본문 — 무엇을/왜. 72자에서 줄바꿈>
```

## type

| type | 용도 |
|---|---|
| feat | 기능 추가 |
| fix | 버그 수정 |
| refactor | 동작 변화 없는 구조 개선 |
| docs | 문서만 변경 |
| chore | 빌드/설정/의존성 |
| test | 테스트 추가·수정 |

## 규칙

- 제목은 한국어 동사 명령형 또는 명사형으로 일관되게.
- scope 는 도메인 패키지명(auth, board, chatbot 등).
- 본문은 "왜"를 우선 설명. "어떻게"는 코드가 말한다.
- 시크릿·토큰·비밀번호를 메시지에 절대 포함하지 않는다.
