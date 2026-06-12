#!/bin/sh
# 백엔드(MCP + admin REST) 실행. 최초 1회: ./setup.sh 로 venv 구성.
cd "$(dirname "$0")" || exit 1
. .venv/bin/activate
[ -f .env ] && export $(grep -v '^#' .env | xargs)
exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8765}"
