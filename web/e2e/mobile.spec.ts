// (11) The worked example on a 360 px wide phone (project "mobile"), and every page at
// that width for the screenshots in docs/images/website (mobile-*.png).
import { expect, test, type Page } from '@playwright/test';
import {
  enterWorkedExample,
  exampleDraft,
  expectAccessible,
  grossOf,
  loginAs,
  logout,
  nextToReviewAndSubmit,
  screenshot,
  withDraft,
} from './helpers';

async function noSideScroll(page: Page) {
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(360);
}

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
  await noSideScroll(page);
  await screenshot(page, 'mobile-quote.png');
  await expectAccessible(page, 'mobile quote');
  await page.getByTestId('accept-STANDARD').click();
  await page.getByTestId('confirm-accept').click();
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('Angenommen');
});

test('mobile 360 px: every page of customers and guests', async ({ page }) => {
  await loginAs(page, 'guest');
  for (const [route, file] of [
    ['/', 'mobile-home.png'],
    ['/impressum', 'mobile-impressum.png'],
    ['/datenschutz', 'mobile-datenschutz.png'],
    ['/agb', 'mobile-agb.png'],
  ]) {
    await page.goto(route as string);
    await expect(page.getByTestId('company-name')).not.toBeEmpty();
    await noSideScroll(page);
    await screenshot(page, file as string);
  }
  // the menu folds into a drawer on phones
  await page.getByTestId('nav-burger').click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await screenshot(page, 'mobile-menu.png');
  await page.keyboard.press('Escape');

  await withDraft(page, exampleDraft());
  await page.goto('/request');
  for (const step of ['who', 'route', 'goods', 'service', 'review']) {
    await expect(page.getByTestId(`step-${step}`)).toBeVisible();
    if (step === 'who') {
      await page.getByLabel('E-Mail').fill('max.mustermann@kunde.example');
    }
    if (step === 'goods') {
      await page.getByTestId('summary-toggle').getByRole('button').click();
      await expect(page.getByTestId('truck-floor')).toBeVisible();
    }
    await noSideScroll(page);
    await screenshot(page, `mobile-request-${step}.png`);
    await expectAccessible(page, `mobile request ${step}`);
    if (step !== 'review') await page.getByTestId('next').click();
  }
  await page.getByTestId('terms-accept').click();
  await page.getByTestId('submit').click();
  await expect(page).toHaveURL(/\/request\/result$/);
  await expect(page.getByTestId('login-prompt')).toBeVisible();
  await noSideScroll(page);
  await screenshot(page, 'mobile-guest-result.png');
  await page.getByTestId('open-quote').click();
  await expect(page.getByTestId('option-STANDARD')).toBeVisible();
  await noSideScroll(page);
  await screenshot(page, 'mobile-guest-quote.png');
});

test('mobile 360 px: my quotes, analyst and admin pages', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  await page.goto('/quotes');
  await expect(page.getByTestId('quote-list')).toBeVisible();
  await noSideScroll(page);
  await screenshot(page, 'mobile-my-quotes.png');
  await expectAccessible(page, 'mobile my quotes');
  await logout(page);

  await loginAs(page, 'dev-analyst');
  await page.goto('/analyst');
  await expect(page.getByTestId('kpi-waiting')).toBeVisible();
  await noSideScroll(page);
  await screenshot(page, 'mobile-analyst-queue.png');
  const first = page.getByTestId('queue').getByRole('link').first();
  if (await first.isVisible()) {
    await first.click();
    await expect(page.getByTestId('margin-gauge')).toBeVisible();
    await noSideScroll(page);
    await screenshot(page, 'mobile-analyst-quote.png');
  }
  await logout(page);

  await loginAs(page, 'dev-admin');
  await page.goto('/admin/users');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await noSideScroll(page);
  await screenshot(page, 'mobile-admin-users.png');
});
