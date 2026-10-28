// Playwright: end-to-end tests in a real browser against the Docker stack
// (https://localhost:8443: Caddy -> API in test mode on freight_test, clock 2026-11-02,
// and Keycloak with the dev realm import). Start the stack first (docs/runbook.md,
// "Tests against the containers"), then: npm run e2e
// The test browser does not use the Windows certificate store, so it accepts Caddy's
// local certificate here (ignoreHTTPSErrors); the API tests check it properly.
import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: process.env.WEB_URL ?? 'https://localhost:8443',
    ignoreHTTPSErrors: true,
    acceptDownloads: true,
    locale: 'de-DE',
    timezoneId: 'Europe/Berlin',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] }, testIgnore: /mobile\.spec/ },
    {
      name: 'mobile',
      use: { ...devices['Pixel 7'], viewport: { width: 360, height: 780 } },
      testMatch: /mobile\.spec/,
    },
  ],
});
