// What the user sees when the API is down or refuses because of too many requests.
import { expect, test } from '@playwright/test';
import { execSync } from 'node:child_process';
import path from 'node:path';
import { exampleDraft, loginAs, nextToReviewAndSubmit, withDraft } from './helpers';

const ROOT = path.resolve(import.meta.dirname, '../..');
const compose = (args: string) => execSync(`docker compose ${args}`, { cwd: ROOT, stdio: 'pipe' });

async function apiReady(base: string): Promise<boolean> {
  try {
    return (await fetch(`${base}/api/ready`)).ok;
  } catch {
    return false;
  }
}

test('(9) API stopped: banner with retry, then the site recovers', async ({ page, baseURL }) => {
  test.setTimeout(150_000);
  await loginAs(page, 'dev-customer-4711');
  await page.goto('/quotes');
  await expect(page.getByTestId('quote-list')).toBeVisible();
  compose('stop api');
  try {
    await page.reload();
    await expect(page.getByTestId('api-down')).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId('api-down')).toContainText('nicht erreichbar');
  } finally {
    compose('start api'); // the same container with its settings (test mode)
  }
  await expect
    .poll(() => apiReady(baseURL as string), { timeout: 90_000, intervals: [2000] })
    .toBe(true);
  // the site may already have noticed the API is back; otherwise "Erneut verbinden"
  const retry = page.getByRole('button', { name: 'Erneut verbinden' });
  if (await retry.isVisible()) await retry.click();
  await expect(page.getByTestId('api-down')).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByTestId('quote-list')).toBeVisible();
});

test('(10) 429: the rate-limit message with the waiting time', async ({ page }) => {
  // The test container runs with raised limits; the answer the API gives at the limit
  // (status 429, Retry-After, ErrorResponse) is played back here.
  await page.route('**/api/v1/quotes', async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    return route.fulfill({
      status: 429,
      headers: {
        'Content-Type': 'application/json',
        'Retry-After': '42',
        'X-Request-ID': 'e2e429',
      },
      body: JSON.stringify({
        schema_version: '1.5',
        request_id: null,
        error_id: null,
        errors: [
          {
            field: null,
            code: 'RATE_LIMITED',
            message_de: 'Zu viele Anfragen. Bitte in 42 Sekunden erneut versuchen.',
            message_en: 'Too many requests. Please try again in 42 seconds.',
          },
        ],
      }),
    });
  });
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page.getByTestId('error')).toContainText(
    'Zu viele Anfragen. Bitte in 42 Sekunden erneut versuchen.',
  );
  await expect(page.getByTestId('error')).toContainText('e2e429');
});
