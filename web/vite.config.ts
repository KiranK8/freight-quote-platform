/// <reference types="vitest/config" />
// Vite: development server (port 5173) and production build (dist/).
// In development every call to /api is forwarded to the quote API on 127.0.0.1:8000
// (127.0.0.1, not localhost: on Windows localhost first tries IPv6 and waits ~2 s).
// In Docker, Caddy does the same forwarding (web/Caddyfile).
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    host: '127.0.0.1',
    proxy: {
      // /api/ready -> /ready (the API's readiness check), like Caddy in Docker
      '/api/ready': { target: 'http://127.0.0.1:8000', rewrite: () => '/ready' },
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
    },
  },
  build: {
    sourcemap: false,
    rollupOptions: {
      output: {
        // React itself in its own file: the browser caches it across releases.
        manualChunks(id: string) {
          if (/node_modules[\\/](react|react-dom|scheduler|react-router)[\\/]/.test(id)) {
            return 'react';
          }
          return undefined;
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
});
