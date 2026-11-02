// Status and badge rules of the quote pages (no amounts are calculated here).
import type { QuoteDetail, QuoteStatus } from '../../api/types';
import type { OptionView } from './OptionCard';

export const CLOSED: QuoteStatus[] = ['DECLINED', 'EXPIRED', 'WITHDRAWN'];

/** The state of the whole request from its options: an accepted option wins, then one
 *  being checked, else the first option's status. */
export function requestStatus(options: QuoteDetail[]): QuoteStatus {
  const statuses = options.map((o) => o.status);
  if (statuses.includes('ACCEPTED')) return 'ACCEPTED';
  if (statuses.includes('PENDING_APPROVAL')) return 'PENDING_APPROVAL';
  return statuses[0] ?? 'SHOWN';
}

export type OptionBadge = 'CHEAPEST' | 'FASTEST';

/** Which options earn a badge - only when it is true and unique: the lowest gross amount
 *  of at least two priced options, the shortest transit time (ref.service_level) of at least
 *  two options. Amounts are compared as the API sent them, nothing is calculated. */
export function optionBadges(
  options: OptionView[],
  transitDays: (level: string) => number | null | undefined,
): Record<string, OptionBadge[]> {
  const out: Record<string, OptionBadge[]> = {};
  const add = (level: string, badge: OptionBadge) => (out[level] = [...(out[level] ?? []), badge]);
  const unique = <T>(items: T[], value: (x: T) => number) => {
    if (items.length < 2) return null;
    const min = Math.min(...items.map(value));
    const best = items.filter((x) => value(x) === min);
    return best.length === 1 ? best[0] : null;
  };
  const priced = options.filter((o) => o.gross_eur !== null && o.gross_eur !== undefined);
  const cheapest = unique(priced, (o) => Number(o.gross_eur));
  if (cheapest) add(cheapest.service_level, 'CHEAPEST');
  const timed = options.filter((o) => typeof transitDays(o.service_level) === 'number');
  const fastest = unique(timed, (o) => transitDays(o.service_level) as number);
  if (fastest) add(fastest.service_level, 'FASTEST');
  return out;
}
