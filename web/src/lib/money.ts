// Amounts are shown exactly as the API returns them (decision 106): the string "592.76"
// is formatted as "592,76 €" (de) or "€592.76" (en). Nothing is added, rounded or
// calculated here - totals and VAT come from the API.

function locale(language: string): string {
  return language.startsWith('en') ? 'en-GB' : 'de-DE';
}

export function formatMoney(value: string | null | undefined, language: string): string {
  if (value === null || value === undefined || value === '') return '';
  return new Intl.NumberFormat(locale(language), {
    style: 'currency',
    currency: 'EUR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value));
}

/** Plain numbers (kg, km, %) as returned, with the language's separators. */
export function formatNumber(
  value: string | number | null | undefined,
  language: string,
  fractionDigits = 0,
): string {
  if (value === null || value === undefined || value === '') return '';
  return new Intl.NumberFormat(locale(language), {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).format(Number(value));
}
