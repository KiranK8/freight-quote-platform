// Login, accounts and HTTPS (phase 11): pending account -> admin links it -> contract
// prices; session ends -> log in again, the form draft is still there; HTTP -> HTTPS.
import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import {
  endSessions,
  exampleDraft,
  expectAccessible,
  grossOf,
  keycloakLogin,
  loginAs,
  nextToReviewAndSubmit,
  screenshot,
  withDraft,
} from './helpers';

const ROOT = path.resolve(import.meta.dirname, '../..');
const PENDING_EMAIL = 'neu.einkauf@maschinenbau-4711.example';

test('pending account waits until an admin links it, then sees contract prices', async ({
  page,
  browser,
}) => {
  test.setTimeout(120_000);
  // the pending person logs in "for the first time" (its account is removed in freight_test)
  execFileSync(
    path.join(ROOT, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'),
    ['scripts/seed_dev_users.py', '--dbname', 'freight_test', '--reset-pending'],
    { cwd: ROOT, stdio: 'pipe' },
  );
  await loginAs(page, 'pending');
  await expect(page.getByTestId('home-pending')).toBeVisible();
  await page.goto('/request');
  await expect(page.getByTestId('pending-account')).toContainText(PENDING_EMAIL);
  await screenshot(page, 'account-pending.png');
  await expectAccessible(page, 'pending account');

  const adminContext = await browser.newContext({ ignoreHTTPSErrors: true });
  const admin = await adminContext.newPage();
  await loginAs(admin, 'dev-admin');
  await admin.goto('/admin/users');
  const row = admin.getByTestId(`user-${PENDING_EMAIL}`);
  await expect(row.getByTestId('link-customer')).toHaveValue('4711'); // from the domain
  await screenshot(admin, 'admin-users.png');
  await expectAccessible(admin, 'admin accounts');
  await row.getByTestId('link').click();
  await expect(admin.getByTestId('admin-empty')).toBeVisible(); // nobody waits any more
  await adminContext.close();

  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-\d{4}-\d{6}$/);
  expect(await grossOf(page, 'STANDARD')).toBe('592,76 €'); // 4711's contract price
});

test('session ends: log in again and the form draft is still there', async ({ page, request }) => {
  await page.clock.install();
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await page.getByTestId('next').click();
  await expect(page.getByTestId('pickup-location')).toHaveValue('20457 Hamburg');

  await endSessions(request, 'dev-customer-4711');
  await page.clock.fastForward('06:00'); // the 5-minute token expires, refreshing fails
  await expect(page).toHaveURL(/\/auth\/realms\/freight\//);
  await keycloakLogin(page, 'kunde4711');
  await expect(page).toHaveURL(/\/request$/);
  await page.getByTestId('next').click();
  await expect(page.getByTestId('pickup-location')).toHaveValue('20457 Hamburg');
  await expect(page.getByTestId('account-menu')).toBeVisible();
});

test('plain HTTP is redirected to HTTPS', async ({ request }) => {
  const answer = await request.get('http://localhost:8080/request?x=1', { maxRedirects: 0 });
  expect(answer.status()).toBe(308);
  expect(answer.headers()['location']).toBe('https://localhost:8443/request?x=1');
});
