// Guest flow: request without an account, private link, wrong token.
import { expect, test } from '@playwright/test';
import {
  exampleDraft,
  expectAccessible,
  loginAs,
  nextToReviewAndSubmit,
  screenshot,
  withDraft,
} from './helpers';

test('(2) guest: private link works, a wrong token shows "not found"', async ({ page }) => {
  await loginAs(page, 'guest');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await page.getByLabel('Firma').fill('Beispiel Handel KG');
  await page.getByLabel('Name').fill('Max Mustermann');
  await page.getByLabel('E-Mail').fill('max.mustermann@kunde.example');
  await page.getByTestId('captcha').check();
  await screenshot(page, 'request-step1-guest.png');
  await nextToReviewAndSubmit(page);

  await expect(page).toHaveURL(/\/request\/result$/);
  const link = page.getByTestId('guest-link');
  await expect(link).toBeVisible();
  expect((await page.getByTestId('gross').innerText()).replace(/\s/g, ' ')).toBe('636,45 €');
  await screenshot(page, 'guest-result.png');
  await expectAccessible(page, 'guest result');
  await link.click();
  await expect(page).toHaveURL(/\/quote\/[A-Za-z0-9_-]{32,}$/);
  await expect(page.getByTestId('option-STANDARD').getByTestId('gross')).toContainText('636,45');
  await expect(page.getByTestId('accept-STANDARD')).toBeVisible();
  await expect(page.getByTestId('change-request')).toHaveCount(0);
  await screenshot(page, 'guest-quote.png');
  await expectAccessible(page, 'guest quote');

  await page.goto(`/quote/${'x'.repeat(43)}`);
  await expect(page.getByTestId('not-found')).toBeVisible();
});
