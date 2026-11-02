// Accessibility scan (axe) and screenshots of every page not covered by the flows.
import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import {
  apiToken,
  exampleDraft,
  expectAccessible,
  grossOf,
  loginAs,
  nextToReviewAndSubmit,
  openLines,
  screenshot,
  withDraft,
} from './helpers';

const ROOT = path.resolve(import.meta.dirname, '../..');

test('home, legal pages, not found and no access', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await page.goto('/');
  await expect(page.getByTestId('company-name')).not.toBeEmpty();
  await screenshot(page, 'home.png');
  await expectAccessible(page, 'home');
  for (const [route, file] of [
    ['/impressum', 'impressum.png'],
    ['/datenschutz', 'datenschutz.png'],
    ['/agb', 'agb.png'],
  ]) {
    await page.goto(route as string);
    await expect(page.getByTestId('legal-placeholder')).toBeVisible();
    await screenshot(page, file as string);
    await expectAccessible(page, route as string);
  }
  await page.goto('/does-not-exist');
  await expect(page.getByTestId('not-found')).toBeVisible();
  await expectAccessible(page, 'not found');
  await page.goto('/analyst');
  await expect(page.getByTestId('no-access')).toBeVisible();
  await expectAccessible(page, 'no access');
});

test('every step of the request form', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft({ serviceLevels: ['STANDARD', 'EXPRESS'] }));
  await page.goto('/request');
  for (const step of ['who', 'route', 'goods', 'service', 'review']) {
    await expect(page.getByTestId(`step-${step}`)).toBeVisible();
    if (step === 'review') await expect(page.getByTestId('terms')).toContainText('netto');
    await screenshot(page, `request-step-${step}.png`);
    await expectAccessible(page, `request step ${step}`);
    if (step !== 'review') await page.getByTestId('next').click();
  }
});

test('English texts', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await page.goto('/');
  await page.getByText('EN', { exact: true }).click(); // the visible label of the switch
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    'Freight prices for Germany in under a minute',
  );
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
});

test('price lines in the page language (German, then English)', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-\d{4}-\d{6}$/);
  await openLines(page, 'STANDARD');
  const lines = page.getByTestId('option-STANDARD').getByRole('table');
  await expect(lines).toContainText('Grundfracht (Zone 7');
  await expect(lines).toContainText('Dieselzuschlag');
  await page.getByText('EN', { exact: true }).click();
  await expect(lines).toContainText('Base freight (zone 7');
  await expect(lines).toContainText('Diesel surcharge');
  await expect(lines).not.toContainText('Grundfracht');
  expect(await grossOf(page, 'STANDARD')).toBe('€592.76');
});

test('analyst: request without a price (over truck capacity)', async ({ page, request }) => {
  // REQ-0029 of the acceptance set cannot be priced as one truck -> NEEDS_APPROVAL
  const body = JSON.parse(
    readFileSync(path.join(ROOT, 'tests/acceptance/requests/REQ-0029.json'), 'utf8'),
  );
  body.request_id = crypto.randomUUID();
  const answer = await request.post('/api/v1/quotes', {
    data: body,
    headers: { Authorization: `Bearer ${await apiToken(request, 'dev-customer-4711')}` },
  });
  expect(answer.status()).toBe(201);
  expect((await answer.json()).request_status).toBe('NEEDS_APPROVAL');
  await loginAs(page, 'dev-analyst');
  await page.goto(`/analyst/requests/${body.request_id}`);
  await expect(page.getByTestId('unpriced-reasons')).toContainText('OVER_TRUCK_CAPACITY');
  await screenshot(page, 'analyst-unpriced.png');
  await expectAccessible(page, 'analyst unpriced request');
});
