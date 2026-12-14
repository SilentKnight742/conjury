/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.CONJURY_UI_PORT ?? 5173),
    // changeOrigin: the backend only answers to its allowed Host headers
    // (127.0.0.1:8000 / localhost:8000 by default; CONJURY_API for another).
    proxy: { '/api': { target: process.env.CONJURY_API ?? 'http://127.0.0.1:8000', changeOrigin: true } },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
  },
})
