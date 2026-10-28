// Business dates (pickup, delivery, valid until) are plain "YYYY-MM-DD" strings from the
// form to the API and back (decision 107). They are never turned into a JavaScript Date:
// `new Date("2026-11-10")` means midnight UTC, which is still 9 November in New York, and
// `toISOString()` turns 10 November 00:30 in Berlin into "2026-11-09". Only formatting
// for the screen happens here, by cutting the string - no time zone can shift a day.

const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

export function isIsoDay(value: unknown): value is string {
  return typeof value === 'string' && ISO_DAY.test(value);
}

/** "2026-11-10" -> "10.11.2026" (de) or "10/11/2026" (en-GB). */
export function formatDay(value: string | null | undefined, language: string): string {
  if (!value) return '';
  const m = ISO_DAY.exec(value.slice(0, 10));
  if (!m) return value;
  const [, y, mo, d] = m;
  return language.startsWith('en') ? `${d}/${mo}/${y}` : `${d}.${mo}.${y}`;
}

/** Date and time of an event (timestamps, not business dates) in Berlin time. */
export function formatTimestamp(value: string | null | undefined, language: string): string {
  if (!value) return '';
  return new Intl.DateTimeFormat(language.startsWith('en') ? 'en-GB' : 'de-DE', {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'Europe/Berlin',
  }).format(new Date(value));
}
