// Helpers of the end-to-end tests: login, filling the form like a user, accessibility
// scan and screenshots. The stack runs on freight_test with the clock 2026-11-02.
import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';
import path from 'node:path';

export const SHOTS = path.resolve(import.meta.dirname, '../../docs/images/website');

/** Development login: the user id the switcher would store, before the page loads. */
export async function loginAs(page: Page, userId: string) {
  await page.addInitScript((id) => {
    window.localStorage.setItem('freight.devUser', id);
    window.localStorage.setItem('freight.language', 'de');
  }, userId);
}

/** A form draft (route, goods, services) as the website keeps it - to start a test at a
 *  later step; the draft is a feature of the form (decision 111). */
export async function withDraft(page: Page, draft: Record<string, unknown>) {
  await page.addInitScript((d) => {
    window.localStorage.setItem('freight.requestDraft', JSON.stringify(d));
  }, draft);
}

export const exampleDraft = (changes: Record<string, unknown> = {}) => ({
  pickup: { plz: '20457', city: 'Hamburg', date: '2026-11-10', timeWindow: '' },
  delivery: { plz: '80331', city: 'München', date: '', deadline: '' },
  lines: [
    {
      quantity: 4,
      packaging: 'EUP',
      length: 120,
      width: 80,
      height: 150,
      weightMode: 'TOTAL',
      weight: 1450,
      stackable: false,
      description: 'Maschinenteile',
    },
  ],
  serviceLevels: ['STANDARD'],
  fixedDate: '',
  fixedTime: '',
  extras: { tail_lift_pickup: false, tail_lift_delivery: true, avis: true, pallet_exchange: true },
  dedicatedTruck: false,
  temperatureControlled: false,
  adr: false,
  unNumbers: '',
  goodsValue: 18000,
  insurance: true,
  ...changes,
});

/** Choose a day in a date picker by its spoken label "10.11.2026" (opens on the current
 *  month; the arrow "Nächster Monat" moves on). */
export async function pickDay(page: Page, testId: string, day: string) {
  await page.getByTestId(testId).click();
  const button = page.getByRole('button', { name: day, exact: true });
  for (let i = 0; i < 4 && !(await button.isVisible()); i += 1) {
    await page.getByRole('button', { name: 'Nächster Monat' }).click();
  }
  await button.click();
}

/** Steps 1-4 with the values already there, then accept the terms and submit. */
export async function nextToReviewAndSubmit(page: Page) {
  for (const step of ['who', 'route', 'goods', 'service']) {
    await expect(page.getByTestId(`step-${step}`)).toBeVisible();
    await page.getByTestId('next').click();
  }
  await expect(page.getByTestId('step-review')).toBeVisible();
  await expect(page.getByTestId('terms')).toContainText('netto');
  await page.getByTestId('terms-accept').click();
  await page.getByTestId('submit').click();
}

/** The worked example typed in through every step (REQ-0002: three options). */
export async function enterWorkedExample(page: Page, reference: string) {
  await page.goto('/request');
  await expect(page.getByTestId('logged-in')).toContainText('4711');
  await page.getByLabel('Ihre Referenz').fill(reference);
  await page.getByTestId('next').click();

  await page.getByTestId('pickup-plz').fill('20457');
  await expect(page.getByTestId('pickup-city')).toHaveValue('Hamburg');
  await pickDay(page, 'pickup-date', '10.11.2026');
  await page.getByTestId('delivery-plz').fill('80331');
  await expect(page.getByTestId('delivery-city')).toHaveValue('München');
  await page.getByTestId('next').click();

  await expect(page.getByTestId('step-goods')).toBeVisible();
  await page.getByLabel('Anzahl').fill('4');
  await page.getByLabel('Länge (cm)').fill('120');
  await page.getByLabel('Breite (cm)').fill('80');
  await page.getByLabel('Höhe (cm)').fill('150');
  await page.getByLabel('Gewicht (kg)').fill('1450');
  await page.getByLabel('Beschreibung').fill('Maschinenteile');
  await page.getByTestId('next').click();

  await expect(page.getByTestId('step-service')).toBeVisible();
  await pickDay(page, 'fixed-date', '12.11.2026');
  await page.getByLabel('Avisierung').check();
  await page.getByLabel('Hebebühne Zustellung').check();
  await page.getByLabel('Palettentausch').check();
  await page.getByLabel('Warenwert (EUR)').fill('18000');
  await page.getByLabel('Transportversicherung').check();
  await page.getByTestId('next').click();

  await expect(page.getByTestId('step-review')).toBeVisible();
  await page.getByTestId('terms-accept').click();
  await page.getByTestId('submit').click();
}

/** No serious or critical accessibility problems on the page (WCAG 2.1 AA rules). */
export async function expectAccessible(page: Page, name: string) {
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  const bad = result.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
  expect(
    bad.map(
      (v) =>
        `${name}: ${v.id} (${v.impact}) ${v.nodes.length}x - ${v.help}: ` +
        v.nodes
          .slice(0, 6)
          .map((n) => `${n.target.join(' ')} [${(n.any[0]?.message ?? '').slice(0, 90)}]`)
          .join(' | '),
    ),
  ).toEqual([]);
}

export async function screenshot(page: Page, file: string) {
  await page.screenshot({ path: path.join(SHOTS, file), fullPage: true });
}

/** The gross amount of an option card as shown, e.g. "592,76 €". */
export async function grossOf(page: Page, level: string) {
  const text = await page.getByTestId(`option-${level}`).getByTestId('gross').innerText();
  return text.replace(/\s/g, ' ');
}
