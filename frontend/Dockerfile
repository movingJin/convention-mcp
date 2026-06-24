# Convention MCP — 프론트엔드(React/Vite) → nginx 정적 서빙
# 1) 빌드 단계
FROM node:20-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# 2) 서빙 단계 — nginx 가 정적 파일을 서빙하고 /api·/mcp 를 백엔드로 프록시
FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
