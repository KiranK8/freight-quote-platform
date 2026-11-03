// Phase 12 end to end: e-mails through the outbox, the mailer and Mailpit; the nightly
// reference run building gold; the hourly maintenance expiring quotes; Keycloak's
// password reset e-mail. The stack runs in test mode (freight_test, clock 2026-11-02).
import { expect, test } from '@playwright/test';
import { readDocument, exampleDraft, loginAs, nextToReviewAndSubmit, withDraft } from './helpers';
import { attachments, mailText, runDag, sql, waitForMail } from './ops';

const SALES = 'sales@example.com';

test.describe.configure({ mode: 'serial' });

test('customer request -> quote 592,76 -> PDF, and the confirmation e-mail', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  const quoteNo = page.url().split('/').pop() as string;
  await expect(page.getByTestId('option-STANDARD').getByTestId('gross')).toHaveText('592,76 €');
  const download = page.waitForEvent('download');
  await page.getByTestId('pdf-STANDARD').click();
  const file = test.info().outputPath('quote.pdf');
  await (await download).saveAs(file);
  expect(readDocument(file).gross).toBe('592.76');
  // "Ihre Frachtanfrage ... ist eingegangen" in German (page language), link to the quote
  const mail = await waitForMail('einkauf.4711@kunde.example', 'ist eingegangen');
  expect(await mailText(mail.ID)).toContain('https://localhost:8443/quotes/Q-');
  expect(quoteNo).toMatch(/^Q-/);
});

test('case 4: approval -> "quote ready" e-mail -> accept -> sales e-mail with PDF', async ({
  page,
  browser,
}) => {
  test.setTimeout(240_000);
  await loginAs(page, 'dev-customer-2250');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  const quoteNo = page.url().split('/').pop() as string;
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('In Prüfung');

  const context = await browser.newContext({ locale: 'de-DE', timezoneId: 'Europe/Berlin' });
  const analyst = await context.newPage();
  await loginAs(analyst, 'dev-analyst');
  await analyst.goto(`/analyst/quotes/${quoteNo}`);
  await analyst.getByTestId('approve').click();
  await analyst.getByTestId('confirm-approve').click();
  await expect(analyst.getByTestId('status').first()).toHaveText('Freigegeben');
  await context.close();

  const ready = await waitForMail(
    'versand.2250@kunde.example',
    `Ihr Angebot ${quoteNo} ist fertig`,
  );
  expect(await mailText(ready.ID)).toContain('523,21 EUR');

  await page.reload();
  await page.getByTestId('accept-STANDARD').click();
  await page.getByTestId('confirm-accept').click();
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('Angenommen');
  const sales = await waitForMail(SALES, `Angebot angenommen: ${quoteNo}`);
  expect(await attachments(sales.ID)).toEqual([`${quoteNo}-v1-de.pdf`]);
});

test('the nightly run puts the quotes into gold.fact_quote', async () => {
  test.setTimeout(20 * 60_000);
  const newest = sql('SELECT max(quote_id) FROM quote.quote');
  runDag('reference_data_nightly', { API__FIXED_TODAY: '2026-11-02' });
  expect(sql(`SELECT count(*) FROM gold.fact_quote WHERE quote_id = '${newest}'`)).not.toBe('0');
  expect(
    sql(
      "SELECT status FROM ops.run_summary WHERE dag = 'reference_data_nightly' ORDER BY started DESC LIMIT 1",
    ),
  ).toBe('SUCCESS');
  await waitForMail('admin@example.com', 'Morgenbericht');
});

test('quote_maintenance expires overdue quotes (fixed clock)', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(page, exampleDraft());
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  const quoteNo = page.url().split('/').pop() as string;
  runDag('quote_maintenance', { API__FIXED_TODAY: '2026-12-01' }); // after valid_until
  expect(
    sql(
      `SELECT status FROM quote.quote WHERE quote_id = '${quoteNo}' ORDER BY version DESC LIMIT 1`,
    ),
  ).toBe('EXPIRED');
  await page.reload();
  await expect(page.getByTestId('option-STANDARD').getByTestId('status')).toHaveText('Abgelaufen');
});

test('password reset e-mail from Keycloak arrives', async ({ page }) => {
  await loginAs(page, 'guest');
  await page.goto('/');
  await page.getByTestId('login').click();
  await page.getByRole('link', { name: /Passwort vergessen|Forgot Password/i }).click();
  await page.locator('#username').fill('einkauf.4711@kunde.example');
  await page.locator('input[type=submit], button[type=submit]').first().click();
  const mail = await waitForMail('einkauf.4711@kunde.example', 'Passwort', 60_000);
  expect(await mailText(mail.ID)).toMatch(/reset-credentials|action-token|login-actions/);
});
