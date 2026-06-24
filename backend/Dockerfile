# Convention MCP — 백엔드(FastAPI + FastMCP)
FROM python:3.11-slim

WORKDIR /app

# 의존성 먼저 설치(레이어 캐시)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드
COPY app ./app

# 런타임 데이터(api_keys.json) 디렉터리 — compose 에서 볼륨 마운트
ENV DATA_DIR=/data \
    DOCS_DIR=/docs \
    HOST=0.0.0.0 \
    PORT=8765
RUN mkdir -p /data /docs

EXPOSE 8765

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
