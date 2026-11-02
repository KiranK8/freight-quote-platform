import { Timeline, Text } from '@mantine/core';
import { Check, CircleDot, Clock, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { QuoteDetail } from '../../api/types';
import { formatDay } from '../../lib/dates';
import { CLOSED, requestStatus } from './status';

/** Requested -> priced (or being checked) -> accepted / declined / expired. */
export function QuoteTimeline({ options }: { options: QuoteDetail[] }) {
  const { t, i18n } = useTranslation();
  const first = options[0];
  if (!first) return null;
  const status = requestStatus(options);
  const lang = i18n.language;
  const priced = status !== 'PENDING_APPROVAL' && status !== 'DRAFT';
  const closed = status === 'ACCEPTED' || CLOSED.includes(status);
  const active = closed ? 2 : 1;
  return (
    <Timeline active={active} bulletSize={26} lineWidth={2} data-testid="timeline">
      <Timeline.Item bullet={<Check size={14} aria-hidden />} title={t('quote.timeline.requested')}>
        <Text size="xs" c="dimmed">
          {formatDay(first.issue_date, lang)}
        </Text>
      </Timeline.Item>
      <Timeline.Item
        bullet={priced ? <Check size={14} aria-hidden /> : <Clock size={14} aria-hidden />}
        title={priced ? t('quote.timeline.priced') : t('quote.timeline.checking')}
      >
        <Text size="xs" c="dimmed">
          {priced
            ? t('quote.validUntil', { date: formatDay(first.valid_until, lang) })
            : t('quote.timeline.checkingText')}
        </Text>
      </Timeline.Item>
      <Timeline.Item
        bullet={
          status === 'ACCEPTED' ? (
            <Check size={14} aria-hidden />
          ) : CLOSED.includes(status) ? (
            <X size={14} aria-hidden />
          ) : (
            <CircleDot size={14} aria-hidden />
          )
        }
        title={closed ? t(`status.${status}`) : t('quote.timeline.decide')}
      >
        <Text size="xs" c="dimmed">
          {closed ? '' : t('quote.timeline.decideText')}
        </Text>
      </Timeline.Item>
    </Timeline>
  );
}
