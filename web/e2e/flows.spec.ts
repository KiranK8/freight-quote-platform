// Approval, validation, decline, change request, my quotes and reject flows against the
// Docker stack (freight_test, clock 2026-11-02). Most start from a form draft (route and
// goods of the worked example) to keep the tests short; flow (1) types everything in.
import { expect, test, type Page } from '@playwright/test';
import {
  exampleDraft,
  expectAccessible,
  loginAs,
  nextToReviewAndSubmit,
  screenshot,
  withDraft,
} from './helpers';

async function submitExample(page: Page, user: string, changes: Record<string, unknown> = {}) {
  await loginAs(page, user);
  await withDraft(page, exampleDraft(changes));
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-\d{4}-\d{6}$/);
  return page.url().split('/').pop() as string;
}

test('(3) case 4: pending without amounts, analyst approves, customer page updates, accept', async ({
  page,
  browser,
}) => {
  test.setTimeout(150_000);
  const quoteNo = await submitExample(page, 'dev-customer-2250');
  const card = page.getByTestId('option-STANDARD');
  await expect(card.getByTestId('status')).toHaveText('In Prüfung');
  await expect(card.getByTestId('pending')).toBeVisible();
  await expect(card).not.toContainText('€');
  await expect(page.getByTestId('accept-STANDARD')).toHaveCount(0);
  await screenshot(page, 'quote-pending.png');

  // the analyst works in a second browser context (another person, another login)
  const context = await browser.newContext({ locale: 'de-DE', timezoneId: 'Europe/Berlin' });
  const analyst = await context.newPage();
  await loginAs(analyst, 'dev-analyst');
  await analyst.goto('/analyst');
  await expect(analyst.getByTestId('queue')).toBeVisible();
  await screenshot(analyst, 'analyst-queue.png');
  await expectAccessible(analyst, 'analyst queue');
  await analyst.goto(`/analyst/quotes/${quoteNo}`);
  await expect(analyst.getByTestId('margin')).toContainText('10,53');
  await expect(analyst.getByTestId('decision-reasons')).toContainText('MARGIN_BELOW_FLOOR');
  await expect(analyst.getByTestId('history-bar')).toBeVisible();
  await screenshot(analyst, 'analyst-quote.png');
  await expectAccessible(analyst, 'analyst quote page');
  await analyst.getByTestId('approve').click();
  await analyst.getByTestId('confirm-approve').click();
  await expect(analyst.getByTestId('status').first()).toHaveText('Freigegeben');
  await analyst.getByTestId('back').click(); // back to the queue
  await expect(analyst).toHaveURL(/\/analyst$/);
  await context.close();

  // the customer's page asks the API again every 60 s while the price is checked
  await expect(card.getByTestId('status')).toHaveText('Freigegeben', { timeout: 75_000 });
  expect((await card.getByTestId('gross').innerText()).replace(/\s/g, ' ')).toBe('523,21 €');
  await page.getByTestId('accept-STANDARD').click();
  await page.getByTestId('confirm-accept').click();
  await expect(card.getByTestId('status')).toHaveText('Angenommen');
});

test('(4) validation: Sunday pickup and unknown postcode at the right fields', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(
    page,
    exampleDraft({
      // 8 November 2026 is a Sunday; the calendar would not offer it, the server decides
      pickup: { plz: '20457', city: 'Hamburg', date: '2026-11-08', timeWindow: '' },
      // postcode area 00 does not exist in Germany
      delivery: { plz: '00001', city: 'Test', date: '', deadline: '' },
    }),
  );
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  const summary = page.getByTestId('error-summary');
  await expect(summary).toBeFocused();
  await expect(summary).toContainText('Sonntag');
  await expect(summary).toContainText('Postleitzahl');
  await expect(page.getByTestId('step-route')).toBeVisible();
  await expect(page.getByTestId('pickup-date')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByTestId('delivery-location')).toHaveAttribute('aria-invalid', 'true');
  await screenshot(page, 'request-errors.png');
  await expectAccessible(page, 'request form with errors');
});

test('(5) decline with a reason', async ({ page }) => {
  await submitExample(page, 'dev-customer-4711');
  await page.getByTestId('decline-STANDARD').click();
  await page.getByTestId('decline-reason').click();
  await page.getByRole('option', { name: 'Sonstiges' }).click();
  await page.getByLabel('Ihr Kommentar').fill('Abholung verschoben');
  await page.getByTestId('confirm-decline').click();
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('Abgelehnt');
  await expect(page.getByTestId('decline-STANDARD')).toHaveCount(0);
});

test('(6) change request: the form is pre-filled and the quote gets version 2', async ({
  page,
}) => {
  const quoteNo = await submitExample(page, 'dev-customer-4711');
  await page.getByTestId('change-request').click();
  await expect(page).toHaveURL(new RegExp(`replaces=${quoteNo}`));
  await expect(page.getByRole('heading', { level: 1 })).toContainText(quoteNo);
  await page.getByTestId('next').click();
  await expect(page.getByTestId('pickup-location')).toHaveValue('20457 Hamburg');
  await page.getByTestId('next').click();
  await page.getByLabel('Anzahl').fill('5');
  await page.getByLabel('Gewicht (kg)').fill('1800');
  await page.getByTestId('next').click();
  await page.getByTestId('next').click();
  await page.getByTestId('terms-accept').click();
  await page.getByTestId('submit').click();
  await expect(page).toHaveURL(new RegExp(`/quotes/${quoteNo}$`));
  await expect(page.getByText('Version 2').first()).toBeVisible();
});

test('(7) my quotes: status filter and reference search', async ({ page }) => {
  const reference = `E2E-7-${Date.now().toString(36)}`;
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await page.getByLabel('Ihre Referenz').fill(reference);
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  const quoteNo = page.url().split('/').pop() as string;
  await page.goto('/quotes');
  await expect(page.getByTestId('quote-list')).toBeVisible();
  await page.getByTestId('reference-search').fill(reference);
  await expect(page.getByTestId('quote-list')).toContainText(quoteNo);
  await screenshot(page, 'my-quotes.png');
  await expectAccessible(page, 'my quotes');
  await page.getByTestId('status-filter').click();
  await page.getByRole('option', { name: 'Abgelaufen' }).click();
  await expect(page.getByTestId('empty')).toBeVisible();
  await page.getByTestId('status-filter').click();
  await page.getByRole('option', { name: 'Angezeigt' }).click();
  await expect(page.getByTestId('quote-list')).toContainText(quoteNo);
});

test('(8) analyst rejects with a message, the customer sees it', async ({ page, browser }) => {
  const quoteNo = await submitExample(page, 'dev-customer-2250');
  const context = await browser.newContext({ locale: 'de-DE' });
  const analyst = await context.newPage();
  await loginAs(analyst, 'dev-analyst');
  await analyst.goto(`/analyst/quotes/${quoteNo}`);
  await analyst.getByTestId('reject').click();
  await analyst.getByTestId('reject-reason').fill('Marge zu niedrig');
  await analyst
    .getByTestId('reject-message')
    .fill('Für diese Strecke können wir derzeit kein Angebot machen.');
  await analyst.getByTestId('confirm-reject').click();
  await expect(analyst.getByTestId('status').first()).toHaveText('Zurückgezogen');
  await context.close();
  await page.reload();
  await expect(page.getByTestId('message-MESSAGE_FROM_PRICING')).toContainText(
    'Für diese Strecke können wir derzeit kein Angebot machen.',
  );
  await expect(page.getByTestId('option-STANDARD')).not.toContainText('€');
});
