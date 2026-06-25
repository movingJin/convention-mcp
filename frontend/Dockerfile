# Convention MCP — 프론트엔드(React/Vite) → nginx 정적 서빙
# 빌드는 CI에서 미리 수행하고(npm run build), 여기서는 결과물(dist)만 서빙한다.
# (서버에서 npm ci/build를 다시 돌리지 않도록 서버 부담을 줄이기 위한 구성)
FROM nginx:1.27-alpine
COPY dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
