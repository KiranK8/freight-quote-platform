// Helpers of the end-to-end tests: real login (Keycloak), filling the form like a user,
// accessibility scan, screenshots and reading downloaded documents. The stack runs on
// freight_test with the clock 2026-11-02 (https://localhost:8443).
import AxeBuilder from '@axe-core/playwright';
import { expect, type APIRequestContext, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import path from 'node:path';

export const SHOTS = path.resolve(import.meta.dirname, '../../docs/images/website');

/** Keycloak accounts of the dev realm import (common/dev_users.py); password from .env. */
const USERNAMES: Record<string, string> = {
  'dev-customer-4711': 'kunde4711',
  'dev-customer-2250': 'kunde2250',
  'dev-customer-blocked': 'gesperrt4711',
  'dev-analyst': 'analyst',
  'dev-admin': 'admin',
  pending: 'neukunde',
};

function envValue(key: string): string {
  const text = readFileSync(path.resolve(import.meta.dirname, '../../.env'), 'utf8');
  const line = text.split(/\r?\n/).find((l) => l.startsWith(`${key}=`));
  if (!line) throw new Error(`${key} missing in .env`);
  return line.slice(key.length + 1).trim();
}

export const testPassword = () => envValue('KEYCLOAK_TEST_PASSWORD');

/** German texts; then the real login: "Anmelden" -> Keycloak's login page -> back.
 *  "guest" only sets the language. Keycloak's session cookie keeps the login for the
 *  following page loads of this test (check-sso). */
export async function loginAs(page: Page, userId: string) {
  await page.addInitScript(() => {
    window.localStorage.setItem('freight.language', 'de');
  });
  if (userId === 'guest') return;
  await page.goto('/');
  await keycloakLogin(page, USERNAMES[userId] ?? userId);
  await expect(page.getByTestId('account-menu')).toBeVisible();
}

/** Log out through the account menu in the header. */
export async function logout(page: Page) {
  await page.getByTestId('account-menu').click();
  await page.getByTestId('logout').click();
}

/** Fill Keycloak's login form (the page the "Anmelden" button leads to). */
export async function keycloakLogin(page: Page, username: string) {
  if (!page.url().includes('/auth/realms/')) await page.getByTestId('login').click();
  await page.locator('#username').fill(username);
  await page.locator('#password').fill(testPassword());
  await page.locator('#kc-login').click();
}

/** An access token for API calls of a test (client "test-runner", dev realm only). */
export async function apiToken(request: APIRequestContext, userId: string): Promise<string> {
  const answer = await request.post('/auth/realms/freight/protocol/openid-connect/token', {
    form: {
      grant_type: 'password',
      client_id: 'test-runner',
      username: USERNAMES[userId] ?? userId,
      password: testPassword(),
    },
  });
  expect(answer.status()).toBe(200);
  return ((await answer.json()) as { access_token: string }).access_token;
}

/** End every Keycloak session of a user (the session "expires" for the test). */
export async function endSessions(request: APIRequestContext, userId: string) {
  const admin = await request.post('/auth/realms/master/protocol/openid-connect/token', {
    form: {
      grant_type: 'password',
      client_id: 'admin-cli',
      username: envValue('KEYCLOAK_ADMIN_USER'),
      password: envValue('KEYCLOAK_ADMIN_PASSWORD'),
    },
  });
  const token = ((await admin.json()) as { access_token: string }).access_token;
  const headers = { Authorization: `Bearer ${token}` };
  const users = await request.get(
    `/auth/admin/realms/freight/users?username=${USERNAMES[userId] ?? userId}&exact=true`,
    { headers },
  );
  const [user] = (await users.json()) as { id: string }[];
  const done = await request.post(`/auth/admin/realms/freight/users/${user!.id}/logout`, {
    headers,
  });
  expect(done.status()).toBe(204);
}

/** Totals of a downloaded PDF or Excel file, read by Python (pdfplumber / openpyxl+pycel):
 *  scripts/read_quote_document.py prints them as JSON. */
export function readDocument(file: string): { quote_no: string; gross: string; net: string } {
  const python = path.resolve(
    import.meta.dirname,
    '../../.venv',
    process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
  );
  const out = execFileSync(python, ['scripts/read_quote_document.py', file], {
    cwd: path.resolve(import.meta.dirname, '../..'),
    encoding: 'utf8',
  });
  return JSON.parse(out);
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
  // wait until the calendar shows its days before deciding to turn the page
  await expect(
    page
      .getByRole('dialog')
      .getByRole('button', { name: /^\d{2}\.\d{2}\.\d{4}$/ })
      .first(),
  ).toBeVisible();
  const button = page.getByRole('button', { name: day, exact: true });
  for (let i = 0; i < 4 && !(await button.isVisible()); i += 1) {
    await page.getByRole('button', { name: 'Nächster Monat' }).click();
  }
  await button.click();
}

/** Type into a "Postcode or city" field and choose a suggestion like a user; with
 *  `showAll` the city's full postcode list is opened first. */
export async function chooseLocation(
  page: Page,
  field: string,
  typed: string,
  label: string,
  showAll = false,
) {
  const input = page.getByTestId(`${field}-location`);
  await input.fill(typed);
  if (showAll) await page.getByTestId(`${field}-show-all`).first().click();
  await page.getByTestId(`${field}-option`).filter({ hasText: label }).first().click();
  // the field shows postcode and place, e.g. "01219 Dresden"
  await expect.poll(async () => (await input.inputValue()).endsWith(label)).toBe(true);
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

/** The worked example typed in through every step of the real form, as customer 4711 or
 *  as a guest (REQ-0002 / REQ-0003 with three options). */
export async function enterWorkedExample(
  page: Page,
  reference: string,
  who: 'customer' | 'guest' = 'customer',
) {
  await page.goto('/request');
  if (who === 'customer') {
    await expect(page.getByTestId('logged-in')).toContainText('4711');
  } else {
    await page.getByLabel('Firma').fill('Beispiel Handel KG');
    await page.getByLabel('Name').fill('Max Mustermann');
    await page.getByLabel('E-Mail').fill('max.mustermann@kunde.example');
  }
  await page.getByLabel('Ihre Referenz').fill(reference);
  if (who === 'guest') await screenshot(page, 'request-step1-guest.png');
  await page.getByTestId('next').click();

  await chooseLocation(page, 'pickup', '20457', '20457 Hamburg');
  await pickDay(page, 'pickup-date', '10.11.2026');
  // the English name, then "show all postcodes" of München and 80331 from that list
  await chooseLocation(page, 'delivery', 'munich', '80331 München', true);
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
  // every extra through its visible checkbox (the label names the Avis explicitly)
  await switchOn(page, 'Avisierung (telefonische Anmeldung)');
  await switchOn(page, 'Hebebühne Zustellung');
  await switchOn(page, 'Palettentausch');
  // the goods value field belongs to the insurance card: it opens with the switch
  await switchOn(page, 'Transportversicherung');
  await page.getByLabel('Warenwert (EUR)').fill('18000');
  await page.getByTestId('next').click();

  await expect(page.getByTestId('step-review')).toBeVisible();
  await page.getByTestId('terms-accept').click();
  await page.getByTestId('submit').click();
}

/** Switch an extra on like a user: a click on the switch's visible track (its input is
 *  covered by the track), then the switch must be on. */
export async function switchOn(page: Page, name: string) {
  const input = page.getByRole('switch', { name, exact: true });
  await input.locator('..').click();
  await expect(input).toBeChecked();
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

/** Unfold the price lines of an option card (folded by default). */
export async function openLines(page: Page, level: string) {
  const toggle = page.getByTestId(`lines-toggle-${level}`);
  if ((await toggle.getAttribute('aria-expanded')) === 'false') await toggle.click();
}

/** The price line of a charge in an option card, e.g. ("Avisierung", "15,00 €"). */
export async function expectLine(page: Page, level: string, text: string, amount: string) {
  await openLines(page, level);
  const row = page.getByTestId(`option-${level}`).getByRole('row').filter({ hasText: text });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(amount);
}
