import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// /api 요청을 FastAPI 백엔드(기본 8765)로 프록시.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8765', changeOrigin: true },
    },
  },
})
