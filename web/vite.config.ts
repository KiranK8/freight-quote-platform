/// <reference types="vitest/config" />
// Vite: development server (http://localhost:5173) and production build (dist/).
// Phase 11: the API is reachable only through Caddy, so in development /api is forwarded
// to https://localhost:8443/api (HTTPS checked against Caddy's root certificate: start
// with `npm run dev`, which sets NODE_EXTRA_CA_CERTS). The login page is Keycloak at
// https://localhost:8443/auth (the realm allows http://localhost:5173 as redirect).
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const STACK = 'https://localhost:8443';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  define: {
    // where keycloak-js finds the login server; the Docker build uses its own origin
    'import.meta.env.VITE_KEYCLOAK_URL': JSON.stringify(
      mode === 'development' ? `${STACK}/auth` : '',
    ),
  },
  server: {
    port: 5173,
    strictPort: true,
    host: 'localhost',
    proxy: {
      '/api': { target: STACK, changeOrigin: true, secure: true },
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
}));
