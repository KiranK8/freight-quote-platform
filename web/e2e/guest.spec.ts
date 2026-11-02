// Guest flow through the real form (no captcha, decision 119): one private link for the
// whole request (decision 123) offered as buttons (open, copy), all options side by side,
// Avis on the bill, PDF through the link, back links, wrong token.
import { expect, test } from '@playwright/test';
import {
  enterWorkedExample,
  expectAccessible,
  expectLine,
  loginAs,
  readDocument,
  screenshot,
} from './helpers';

test('(2) guest: one link per request, open and copy buttons, Avis, PDF, back', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await loginAs(page, 'guest');
  await enterWorkedExample(page, 'GAST-E2E', 'guest');

  await expect(page).toHaveURL(/\/request\/result$/);
  await expect(page.getByText(/^https?:\/\//)).toHaveCount(0); // no raw addresses
  await expect(page.getByTestId('guest-link-box')).toContainText('Speichern Sie diesen Link');
  await page.getByTestId('copy-link').click();
  await expect(page.getByTestId('copy-status')).toHaveText('Link kopiert');
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toMatch(/^https:\/\/localhost:8443\/guest\/[A-Za-z0-9_-]{32,}$/);
  // existing customers are invited to log in, new ones to request an account
  await expect(page.getByTestId('login-prompt')).toContainText('Schon Kunde?');
  await expect(page.getByTestId('guest-login')).toBeVisible();
  await expect(page.getByTestId('guest-register')).toBeVisible();
  await screenshot(page, 'guest-result.png');
  await expectAccessible(page, 'guest result');

  await page.getByTestId('open-quote').click();
  await expect(page).toHaveURL(/\/guest\/[A-Za-z0-9_-]{32,}$/);
  for (const level of ['STANDARD', 'EXPRESS', 'FIXED_DAY']) {
    await expect(page.getByTestId(`option-${level}`)).toBeVisible(); // side by side
  }
  await expect(page.getByTestId('option-STANDARD').getByTestId('gross')).toContainText('636,45');
  await expectLine(page, 'STANDARD', 'Avisierung', '15,00');
  await expectLine(page, 'STANDARD', 'Grundfracht (Zone 7, 2.001\u20132.500 kg)', '');
  await expect(page.getByTestId('accept-STANDARD')).toBeVisible();
  await expect(page.getByTestId('change-request')).toHaveCount(0);
  // the guest's PDF through the private link: same total as on the page
  const download = page.waitForEvent('download');
  await page.getByTestId('pdf-STANDARD').click();
  const file = test.info().outputPath('guest.pdf');
  await (await download).saveAs(file);
  expect(readDocument(file).gross).toBe('636.45');
  await screenshot(page, 'guest-quote.png');
  await expectAccessible(page, 'guest quote');

  // back to the result page (came from there), the buttons are still there
  await page.getByTestId('back').click();
  await expect(page).toHaveURL(/\/request\/result$/);
  await expect(page.getByTestId('open-quote')).toBeVisible();

  // the copied link opened directly (e-mail, bookmark): back leads to the start page
  await page.goto(copied);
  await expect(page.getByTestId('option-STANDARD')).toBeVisible();
  await page.getByTestId('back').click();
  await expect(page).toHaveURL(/\/$/);

  await page.goto(`/guest/${'x'.repeat(43)}`);
  await expect(page.getByTestId('not-found')).toBeVisible();
});
