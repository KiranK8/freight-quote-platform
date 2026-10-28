import { Alert, Anchor, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, useLocation } from 'react-router';
import type { QuoteResponse } from '../../api/types';
import { usePageTitle } from '../../components/usePageTitle';
import { apiText } from '../../i18n';
import { OptionCard } from '../quote/OptionCard';

/** Answer of a submission without a customer quote page: guests (with their private
 *  links) and requests that could not be priced. Kept only in memory (no storage). */
export function GuestResultPage() {
  const { t, i18n } = useTranslation();
  const location = useLocation();
  const answer = (location.state as { answer?: QuoteResponse } | null)?.answer;
  usePageTitle(t('request.guestResult.title'));
  if (!answer) return <Navigate to="/" replace />;
  return (
    <Stack>
      <Title order={1}>{t('request.guestResult.title')}</Title>
      {answer.messages.map((m) => (
        <Alert key={m.code} color="blue" role="status">
          {apiText(m, i18n.language)}
        </Alert>
      ))}
      {answer.options.some((o) => o.guest_link) && (
        <Text fw={600}>{t('request.guestResult.lead')}</Text>
      )}
      {answer.options.map((o) => (
        <Stack key={o.quote_number ?? o.service_level} gap={4}>
          <OptionCard option={o} />
          {o.guest_link && (
            <Anchor component={Link} to={o.guest_link} data-testid="guest-link">
              {t('request.guestResult.open')}: {window.location.origin}
              {o.guest_link}
            </Anchor>
          )}
        </Stack>
      ))}
    </Stack>
  );
}
