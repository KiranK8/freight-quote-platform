// Phase 11 design round: home quick start, the prefilled Euro pallet, the info boxes, the
// route map and truck floor from the measures preview, honest badges, "Why this price?",
// the analyst KPI tiles.
import { expect, test } from '@playwright/test';
import {
  exampleDraft,
  expectAccessible,
  loginAs,
  nextToReviewAndSubmit,
  chooseLocation,
  pickDay,
  screenshot,
  withDraft,
} from './helpers';

test('quick start on the home page opens the form with route and day filled in', async ({
  page,
}) => {
  await loginAs(page, 'dev-customer-4711');
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    'Frachtpreise für Deutschland in unter einer Minute',
  );
  await expect(page.getByTestId('trust')).toContainText('14 Tage');
  await expect(page.getByTestId('faq')).toBeVisible();
  // website settings (decision 133): no fixed delivery time, no legal links, no VAT line
  await expect(page.getByTestId('service-levels').getByTestId('level-STANDARD')).toBeVisible();
  await expect(page.getByTestId('level-FIXED_TIME')).toHaveCount(0);
  await expect(page.getByTestId('legal-links')).toHaveCount(0);
  await expect(page.locator('footer')).not.toContainText('Umsatzsteuer');
  // without a chosen suggestion nothing starts
  await page.getByTestId('quick-go').click();
  await expect(page.getByTestId('quick-start')).toContainText('Bitte wählen Sie einen Vorschlag');
  await chooseLocation(page, 'quick-pickup', '20457', '20457 Hamburg');
  await chooseLocation(page, 'quick-delivery', '80331', '80331 München');
  await pickDay(page, 'quick-date', '10.11.2026');
  await page.getByTestId('quick-go').click();
  await expect(page).toHaveURL(/\/request\?pickup=20457&.*delivery=80331&.*date=2026-11-10$/);
  await page.getByTestId('next').click();
  await expect(page.getByTestId('pickup-location')).toHaveValue('20457 Hamburg');
  await expect(page.getByTestId('delivery-location')).toHaveValue('80331 München');
  await expect(page.getByTestId('pickup-date')).toContainText('10.11.2026');
  // the route map appears in the summary once both postcodes are known
  await expect(page.getByTestId('route-map')).toBeVisible();
  await expect(page.getByTestId('route-km')).toContainText('764');
});

test('goods step: prefilled Euro pallet, info boxes, truck floor, non-binding text', async ({
  page,
}) => {
  await loginAs(page, 'dev-customer-4711');
  await page.goto(
    '/request?pickup=20457&pickupCity=Hamburg&delivery=80331&deliveryCity=M%C3%BCnchen&date=2026-11-10',
  );
  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-route')).toBeVisible();
  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-goods')).toBeVisible();

  // one Euro pallet line, 120 x 80, not stackable; quantity, height and weight empty
  await expect(page.getByTestId('pack-0-EUP')).toHaveAttribute('aria-checked', 'true');
  await expect(page.getByLabel('Länge (cm)')).toHaveValue('120');
  await expect(page.getByLabel('Breite (cm)')).toHaveValue('80');
  for (const label of ['Anzahl', 'Höhe (cm)', 'Gewicht (kg)']) {
    await expect(page.getByLabel(label)).toHaveValue('');
  }
  await expect(page.getByLabel('stapelbar')).not.toBeChecked();
  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-goods')).toBeVisible(); // required fields stop it

  // the shipment-type limits from the rules and the quote term about exact data
  await expect(page.getByTestId('type-info')).toContainText('3.000 kg');
  await expect(page.getByTestId('type-info')).toContainText('eigenen Lkw');
  await expect(page.getByTestId('exact-sizes')).toContainText('Neuberechnung');

  await page.getByLabel('Anzahl').fill('4');
  await page.getByLabel('Höhe (cm)').fill('150');
  await page.getByLabel('Gewicht (kg)').fill('1450');
  await expect(page.getByTestId('truck-floor')).toBeVisible();
  await expect(page.getByTestId('truck-ldm')).toContainText('von 13,6 Lademetern');
  await expect(page.getByTestId('type-result')).toContainText('Stückgut');
  await expect(page.getByTestId('chargeable-weight')).toContainText('Frachtpflichtiges Gewicht');
  await screenshot(page, 'request-goods-truck.png');
  await expectAccessible(page, 'goods step with truck floor');

  // a packaging card fills the sizes of its type
  await page.getByTestId('pack-0-IND_PAL').click();
  await expect(page.getByLabel('Breite (cm)')).toHaveValue('100');
  await page.getByTestId('pack-0-EUP').click();

  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-service')).toBeVisible();
  await expect(page.getByTestId('level-FIXED_DAY')).toBeVisible();
  await expect(page.getByTestId('level-FIXED_TIME')).toHaveCount(0); // not offered here
  await pickDay(page, 'fixed-date', '12.11.2026'); // Fixtermin (Tag) is compared by default
  // a click on the card head switches an extra, exactly once
  await page
    .getByTestId('extra-extras-avis')
    .getByText('Avisierung (telefonische Anmeldung)')
    .click();
  await expect(
    page.getByLabel('Avisierung (telefonische Anmeldung)', { exact: true }),
  ).toBeChecked();
  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-review')).toBeVisible();
  await expect(page.getByTestId('non-binding')).toContainText('unverbindlich');
});

test('quote page: badges, why this price, timeline, print view', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await withDraft(
    page,
    exampleDraft({ serviceLevels: ['STANDARD', 'EXPRESS', 'FIXED_DAY'], fixedDate: '2026-11-12' }),
  );
  await page.goto('/request');
  await nextToReviewAndSubmit(page);
  await expect(page).toHaveURL(/\/quotes\/Q-/);
  await expect(page.getByTestId('option-STANDARD').getByTestId('badge-cheapest')).toBeVisible();
  await expect(page.getByTestId('option-EXPRESS').getByTestId('badge-fastest')).toBeVisible();
  await expect(page.getByTestId('badge-cheapest')).toHaveCount(1);
  await expect(page.getByTestId('option-STANDARD').getByTestId('net-vat')).toContainText('USt.');
  await expect(page.getByTestId('timeline')).toContainText('Preise berechnet');
  await expect(page.getByTestId('non-binding')).toBeVisible();
  await expect(page.getByTestId('why-price')).toContainText('Warum dieser Preis?');
  await expect(page.getByTestId('why-km')).toContainText('764');
  await expect(page.getByTestId('why-price').getByTestId('route-map')).toBeVisible();
  await expect(page.getByTestId('why-price').getByTestId('truck-floor')).toBeVisible();
  await page.getByTestId('lines-toggle-STANDARD').click();
  await expect(page.getByTestId('option-STANDARD').getByRole('table')).toContainText('Grundfracht');
  await screenshot(page, 'quote-why-price.png');
  await expectAccessible(page, 'quote with why this price');
  await page.emulateMedia({ media: 'print' });
  await expect(page.getByTestId('company-name')).toBeHidden();
  await expect(page.getByTestId('accept-STANDARD')).toBeHidden();
  await page.emulateMedia({ media: 'screen' });
});

test('analyst queue: KPI tiles from the summary', async ({ page }) => {
  await loginAs(page, 'dev-analyst');
  await page.goto('/analyst');
  for (const kpi of ['kpi-waiting', 'kpi-oldest', 'kpi-approved', 'kpi-margin']) {
    await expect(page.getByTestId(kpi)).toBeVisible();
  }
  await expect(page.getByTestId('kpi-waiting')).not.toContainText('–');
  await expectAccessible(page, 'analyst queue with KPIs');
});
