import type { TFunction } from 'i18next';
import { formatDay } from '../../lib/dates';

/** Screen readers hear the whole date of a calendar day ("10.11.2026", not "10") and
 *  named month arrows (WCAG 4.1.2). Mantine passes the day as "YYYY-MM-DD" string. */
export function datePickerA11y(t: TFunction, language: string) {
  return {
    getDayAriaLabel: (day: string) => formatDay(String(day).slice(0, 10), language),
    ariaLabels: {
      nextMonth: t('request.route.nextMonth'),
      previousMonth: t('request.route.previousMonth'),
      nextYear: t('request.route.nextYear'),
      previousYear: t('request.route.previousYear'),
      nextDecade: t('request.route.nextDecade'),
      previousDecade: t('request.route.previousDecade'),
      monthLevelControl: t('request.route.chooseMonth'),
      yearLevelControl: t('request.route.chooseYear'),
    },
  };
}
