// Customer flows against the Docker stack (freight_test, clock 2026-11-02).
import { expect, test } from '@playwright/test';
import { enterWorkedExample, expectAccessible, grossOf, loginAs, screenshot } from './helpers';

const unique = (prefix: string) => `${prefix}-${Date.now().toString(36)}`;

test('(1) worked example as 4711: three options, accept Standard, others withdrawn', async ({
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
  await screenshot(page, 'quote-three-options.png');
  await expectAccessible(page, 'quote page');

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
});
