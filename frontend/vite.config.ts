import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // FastAPI serves this folder, so the app and the API share one address.
  build: { outDir: '../backend/web_build', emptyOutDir: true, assetsInlineLimit: 0 },
  test: { environment: 'jsdom', include: ['tests/**/*.test.{ts,tsx}'] },
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
