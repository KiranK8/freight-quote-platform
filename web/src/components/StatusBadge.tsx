import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { QuoteStatus } from '../api/types';

// Light backgrounds with dark text: about 15:1 contrast (WCAG AA needs 4.5:1).
const COLORS: Record<QuoteStatus, string> = {
  DRAFT: 'gray.2',
  SHOWN: 'blue.2',
  PENDING_APPROVAL: 'yellow.3',
  APPROVED: 'teal.2',
  ACCEPTED: 'green.3',
  DECLINED: 'gray.3',
  EXPIRED: 'orange.3',
  WITHDRAWN: 'gray.3',
};

/** Colour plus text: the colour is never the only signal (accessibility). */
export function StatusBadge({ status }: { status: QuoteStatus }) {
  const { t } = useTranslation();
  return (
    <Badge color={COLORS[status]} c="dark.9" variant="filled" size="lg" data-testid="status">
      {t(`status.${status}`)}
    </Badge>
  );
}
