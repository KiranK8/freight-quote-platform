// Customer flows against the Docker stack (freight_test, clock 2026-11-02).
import { expect, test } from '@playwright/test';
import {
  enterWorkedExample,
  expectAccessible,
  expectLine,
  grossOf,
  loginAs,
  readDocument,
  screenshot,
} from './helpers';

const unique = (prefix: string) => `${prefix}-${Date.now().toString(36)}`;

test('(1) worked example as 4711: three options, PDF/Excel, accept Standard, logout', async ({
  page,
}) => {
  await loginAs(page, 'dev-customer-4711');
  await enterWorkedExample(page, unique('E2E-1'));
  await expect(page).toHaveURL(/\/quotes\/Q-\d{4}-\d{6}$/);
  await expect(page.getByTestId('option-STANDARD')).toBeVisible();
  await expect(page.getByTestId('option-EXPRESS')).toBeVisible();
  await expect(page.getByTestId('option-FIXED_DAY')).toBeVisible();
  expect(await grossOf(page, 'STANDARD')).toBe('592,76 €');
  expect(await grossOf(page, 'EXPRESS')).toBe('738,06 €');
  expect(await grossOf(page, 'FIXED_DAY')).toBe('616,56 €');
  await expect(page.getByTestId('chargeable')).toContainText('2.400 kg');
  await expectLine(page, 'STANDARD', 'Avisierung', '15,00'); // ticked in the real form
  await expectLine(page, 'STANDARD', 'Grundfracht (Zone 7, 2.001\u20132.500 kg)', '379,20');
  await screenshot(page, 'quote-three-options.png');
  await expectAccessible(page, 'quote page');

  // PDF and Excel of the Standard option show the same total as the page
  for (const kind of ['pdf', 'xlsx'] as const) {
    const download = page.waitForEvent('download');
    await page.getByTestId(`${kind}-STANDARD`).click();
    const file = test.info().outputPath(`standard.${kind}`);
    await (await download).saveAs(file);
    const read = readDocument(file);
    expect([read.gross, read.net]).toEqual(['592.76', '498.12']);
    expect((await download).suggestedFilename()).toMatch(/^Q-\d{4}-\d{6}-v1-de\.(pdf|xlsx)$/);
  }

  await page.getByTestId('accept-STANDARD').click();
  await expect(page.getByRole('dialog')).toContainText('592,76');
  await page.getByTestId('confirm-accept').click();
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('Angenommen');
  await expect(page.getByTestId('option-EXPRESS').getByTestId('status')).toHaveText(
    'Zurückgezogen',
  );
  await expect(page.getByTestId('option-FIXED_DAY').getByTestId('status')).toHaveText(
    'Zurückgezogen',
  );
  await expect(page.getByTestId('accept-STANDARD')).toHaveCount(0);
  await screenshot(page, 'quote-accepted.png');

  // back to "My quotes" (a real link, also after a reload)
  await page.reload();
  await page.getByTestId('back').click();
  await expect(page).toHaveURL(/\/quotes$/);
  await expect(page.getByTestId('quote-list')).toBeVisible();

  await page.getByTestId('logout').click();
  await expect(page.getByTestId('login')).toBeVisible();
  await page.goto('/quotes');
  await expect(page.getByTestId('login-needed')).toBeVisible(); // nothing left behind
});
