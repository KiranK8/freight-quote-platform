import { Badge } from '@mantine/core';
import { Ban, Check, CheckCheck, Clock, Eye, FilePen, Hourglass, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { QuoteStatus } from '../api/types';

// Light token backgrounds with their text colour, every pair at least 4.5:1 (docs/design.md).
const STYLE: Record<QuoteStatus, { color: string; icon: React.ReactNode }> = {
  DRAFT: { color: 'gray', icon: <FilePen size={12} aria-hidden /> },
  SHOWN: { color: 'brand', icon: <Eye size={12} aria-hidden /> },
  PENDING_APPROVAL: { color: 'orange', icon: <Hourglass size={12} aria-hidden /> },
  APPROVED: { color: 'teal', icon: <Check size={12} aria-hidden /> },
  ACCEPTED: { color: 'green', icon: <CheckCheck size={12} aria-hidden /> },
  DECLINED: { color: 'red', icon: <X size={12} aria-hidden /> },
  EXPIRED: { color: 'gray', icon: <Clock size={12} aria-hidden /> },
  WITHDRAWN: { color: 'gray', icon: <Ban size={12} aria-hidden /> },
};

/** Icon plus text: the colour is never the only signal (accessibility). */
export function StatusBadge({
  status,
  testId = 'status',
}: {
  status: QuoteStatus;
  testId?: string;
}) {
  const { t } = useTranslation();
  const style = STYLE[status];
  return (
    <Badge
      color={style.color}
      variant="light"
      size="lg"
      radius="sm"
      leftSection={style.icon}
      styles={{ label: { textTransform: 'none', fontWeight: 600 } }}
      data-testid={testId}
    >
      {t(`status.${status}`)}
    </Badge>
  );
}
