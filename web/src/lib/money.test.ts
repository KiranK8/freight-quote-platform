import { describe, expect, it } from 'vitest';
import { formatMoney, formatNumber } from './money';

const plain = (s: string) => s.replace(/\s/g, ' ');

describe('amounts are formatted, never calculated', () => {
  it('formats the worked example in German and English', () => {
    expect(plain(formatMoney('592.76', 'de'))).toBe('592,76 €');
    expect(formatMoney('592.76', 'en')).toBe('€592.76');
    expect(plain(formatMoney('5331.34', 'de'))).toBe('5.331,34 €');
    expect(plain(formatMoney('-30.34', 'de'))).toBe('-30,34 €');
  });

  it('shows nothing for a missing amount (price being checked)', () => {
    expect(formatMoney(null, 'de')).toBe('');
    expect(formatMoney(undefined, 'de')).toBe('');
  });

  it('formats kg with separators', () => {
    expect(formatNumber('2400.000', 'de')).toBe('2.400');
    expect(formatNumber('2400.000', 'en')).toBe('2,400');
  });
});
