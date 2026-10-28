import { afterEach, describe, expect, it } from 'vitest';
import { formatDay, isIsoDay } from './dates';
import { toBody, defaultValues } from '../features/request/model';

const ORIGINAL_TZ = process.env.TZ;
afterEach(() => {
  process.env.TZ = ORIGINAL_TZ;
});

describe('business dates stay "YYYY-MM-DD" strings', () => {
  // West of UTC (New York, UTC-5) and east of UTC (Auckland, UTC+13): the two places where
  // Date parsing moves a day.
  for (const tz of ['America/New_York', 'Pacific/Auckland', 'Europe/Berlin']) {
    it(`shows 10.11.2026 and sends 2026-11-10 in ${tz}`, () => {
      process.env.TZ = tz;
      expect(formatDay('2026-11-10', 'de')).toBe('10.11.2026');
      expect(formatDay('2026-11-10', 'en')).toBe('10/11/2026');
      const values = {
        ...defaultValues(false),
        pickup: { ...defaultValues(false).pickup, date: '2026-11-10' },
      };
      expect(toBody(values, 'id', null).pickup.date).toBe('2026-11-10');
    });
  }

  it('documents the bug the rule avoids: Date parsing shifts the day west of UTC', () => {
    process.env.TZ = 'America/New_York';
    // "2026-11-10" is read as midnight UTC = 9 November, 19:00 in New York
    expect(new Date('2026-11-10').getDate()).toBe(9);
  });

  it('recognises valid business dates only', () => {
    expect(isIsoDay('2026-11-10')).toBe(true);
    expect(isIsoDay('10.11.2026')).toBe(false);
    expect(isIsoDay('')).toBe(false);
  });
});
