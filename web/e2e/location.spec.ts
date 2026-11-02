// "Postcode or city" (contract 1.7, decision 132): suggestions from the location search,
// postcode and place filled together, Germany only, no value without a suggestion.
import { expect, test } from '@playwright/test';
import { chooseLocation, expectAccessible, loginAs, pickDay, screenshot } from './helpers';

test('postcode or city: suggestions, keyboard, field error for unknown text', async ({ page }) => {
  await loginAs(page, 'dev-customer-4711');
  await page.goto('/request');
  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-route')).toBeVisible();

  // a postcode gives its town
  await chooseLocation(page, 'pickup', '01219', '01219 Dresden');
  await pickDay(page, 'pickup-date', '10.11.2026');

  // the English name, shown with the German one and the state
  const delivery = page.getByTestId('delivery-location');
  await delivery.fill('munich');
  const options = page.getByTestId('delivery-option');
  await expect(options.first()).toContainText('München (Munich)');
  await expect(options.first()).toContainText('Bayern');
  await expect(page.getByTestId('delivery-show-all')).toContainText('Postleitzahlen');
  await expect(delivery).toHaveAttribute('aria-expanded', 'true');
  await screenshot(page, 'location-suggestions.png');
  await expectAccessible(page, 'location suggestions open');
  // keyboard: first suggestion with Enter
  await delivery.press('ArrowDown'); // to "show all postcodes"
  await delivery.press('ArrowUp'); // back to the first suggestion
  await delivery.press('Enter');
  await expect(delivery).toHaveValue(/^803\d\d München$/);

  // text that matches nothing: the hint, and the step does not go on
  await delivery.fill('Wien');
  await expect(
    page.getByText('Nur Adressen in Deutschland – bitte wählen Sie einen Vorschlag.'),
  ).toBeVisible();
  await delivery.press('Escape');
  await page.getByTestId('next').click();
  await expect(page.getByTestId('step-route')).toBeVisible();
  await expect(delivery).toHaveAttribute('aria-invalid', 'true');
  await expect(delivery).toBeFocused(); // the first field with an error

  // typing errors still find the town
  await chooseLocation(page, 'delivery', 'Dresdn', 'Dresden');
});
