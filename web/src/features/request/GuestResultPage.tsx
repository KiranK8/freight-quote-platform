import { Alert, Button, Group, Paper, Stack, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, useLocation } from 'react-router';
import type { QuoteResponse } from '../../api/types';
import { usePageTitle } from '../../components/usePageTitle';
import { apiText } from '../../i18n';
import { OptionCard } from '../quote/OptionCard';

/** Answer of a submission without a customer quote page: guests (one private link for
 *  the whole request, decision 123) and requests that could not be priced. Kept only in
 *  memory (no storage). The link is offered as buttons, never as a raw address. */
export function GuestResultPage() {
  const { t, i18n } = useTranslation();
  const location = useLocation();
  const answer = (location.state as { answer?: QuoteResponse } | null)?.answer;
  const [copied, setCopied] = useState<'yes' | 'failed' | null>(null);
  usePageTitle(t('request.guestResult.title'));
  if (!answer) return <Navigate to="/" replace />;
  const link = answer.guest_link ?? answer.options.find((o) => o.guest_link)?.guest_link;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${link}`);
      setCopied('yes');
    } catch {
      setCopied('failed');
    }
  };
  return (
    <Stack>
      <Title order={1}>{t('request.guestResult.title')}</Title>
      {answer.messages.map((m) => (
        <Alert key={m.code} color="blue" role="status">
          {apiText(m, i18n.language)}
        </Alert>
      ))}
      {link && (
        <Paper withBorder p="md" data-testid="guest-link-box">
          <Stack gap="sm">
            <Text fw={600}>{t('request.guestResult.lead')}</Text>
            <Group gap="sm">
              <Button component={Link} to={link} state={{ answer }} data-testid="open-quote">
                {t('request.guestResult.open')}
              </Button>
              <Button variant="default" onClick={() => void copy()} data-testid="copy-link">
                {t('request.guestResult.copy')}
              </Button>
            </Group>
            <Text size="sm" role="status" aria-live="polite" data-testid="copy-status">
              {copied === 'yes'
                ? t('request.guestResult.copied')
                : copied === 'failed'
                  ? t('request.guestResult.copyFailed')
                  : ''}
            </Text>
          </Stack>
        </Paper>
      )}
      {answer.options.map((o) => (
        <OptionCard key={o.quote_number ?? o.service_level} option={o} />
      ))}
    </Stack>
  );
}
