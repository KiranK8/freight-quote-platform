// (11) The worked example on a 360 px wide phone (project "mobile").
import { expect, test } from '@playwright/test';
import { enterWorkedExample, expectAccessible, grossOf, loginAs, screenshot } from './helpers';

test('(11) mobile 360 px: worked example, cards stacked, accept Standard', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await enterWorkedExample(page, `E2E-11-${Date.now().toString(36)}`);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  expect(await grossOf(page, 'STANDARD')).toBe('592,76 €');
  expect(await grossOf(page, 'EXPRESS')).toBe('738,06 €');
  expect(await grossOf(page, 'FIXED_DAY')).toBe('616,56 €');
  // stacked: the cards start at the same left edge, one below the other
  const a = await page.getByTestId('option-STANDARD').boundingBox();
  const b = await page.getByTestId('option-EXPRESS').boundingBox();
  expect(a && b && Math.abs(a.x - b.x) < 2 && b.y > a.y).toBeTruthy();
  // no horizontal scrolling
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(360);
  await screenshot(page, 'mobile-quote.png');
  await expectAccessible(page, 'mobile quote');
  await page.getByTestId('accept-STANDARD').click();
  await page.getByTestId('confirm-accept').click();
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('Angenommen');
});
