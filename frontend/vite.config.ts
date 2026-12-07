import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 后端地址：与后端 .env 的 APP_PORT 保持一致（当前 10086）
const BACKEND_TARGET = 'http://127.0.0.1:10086'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    port: 5173,
    host: '0.0.0.0',
    proxy: {
      // HTTP API：知识域 / 问答域 / 认证等全部转发到后端
      '/api': { target: BACKEND_TARGET, changeOrigin: true },
      '/knowledge': { target: BACKEND_TARGET, changeOrigin: true },
      '/microapp': { target: BACKEND_TARGET, changeOrigin: true, ws: true },
      '/documents': { target: BACKEND_TARGET, changeOrigin: true },
      // 根路径探活（后端 / 与 /api/v1/healthz）
      '/api/v1/healthz': { target: BACKEND_TARGET, changeOrigin: true }
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: false
  }
})