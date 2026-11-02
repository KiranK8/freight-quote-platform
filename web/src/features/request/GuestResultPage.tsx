import { Alert, Box, Button, Group, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { BookmarkCheck, ExternalLink, Link2, LogIn, UserPlus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, useLocation } from 'react-router';
import { useFormOptions } from '../../api/hooks';
import type { QuoteResponse } from '../../api/types';
import { useAuth } from '../../auth/context';
import { usePageTitle } from '../../components/usePageTitle';
import { apiText } from '../../i18n';
import { OptionCard } from '../quote/OptionCard';
import { optionBadges } from '../quote/status';

/** Answer of a submission without a customer quote page: guests (one private link for
 *  the whole request, decision 123) and requests that could not be priced. Kept only in
 *  memory (no storage). The link is offered as buttons, never as a raw address. */
export function GuestResultPage() {
  const { t, i18n } = useTranslation();
  const location = useLocation();
  const { ready, role, login, register } = useAuth();
  const formOptions = useFormOptions();
  const answer = (location.state as { answer?: QuoteResponse } | null)?.answer;
  const [copied, setCopied] = useState<'yes' | 'failed' | null>(null);
  usePageTitle(t('request.guestResult.title'));
  if (!answer) return <Navigate to="/" replace />;
  const link = answer.guest_link ?? answer.options.find((o) => o.guest_link)?.guest_link;
  const badges = optionBadges(
    answer.options,
    (level) => formOptions.data?.service_levels.find((s) => s.code === level)?.transit_days,
  );
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${link}`);
      setCopied('yes');
      notifications.show({ color: 'green', message: t('request.guestResult.copied') });
    } catch {
      setCopied('failed');
    }
  };
  return (
    <Stack gap="lg">
      <Title order={1}>{t('request.guestResult.title')}</Title>
      {answer.messages.map((m) => (
        <Alert key={m.code} color="brand" role="status">
          {apiText(m, i18n.language)}
        </Alert>
      ))}
      {link && (
        <Box className="surface" p="lg" data-testid="guest-link-box">
          <Group gap="md" wrap="nowrap" align="flex-start">
            <span className="icon-tile teal">
              <BookmarkCheck size={22} aria-hidden />
            </span>
            <Stack gap="sm">
              <Text fw={600}>{t('request.guestResult.lead')}</Text>
              <Group gap="sm">
                <Button
                  component={Link}
                  to={link}
                  state={{ answer }}
                  leftSection={<ExternalLink size={16} aria-hidden />}
                  data-testid="open-quote"
                >
                  {t('request.guestResult.open')}
                </Button>
                <Button
                  variant="default"
                  leftSection={<Link2 size={16} aria-hidden />}
                  onClick={() => void copy()}
                  data-testid="copy-link"
                >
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
          </Group>
        </Box>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        {answer.options.map((o) => (
          <OptionCard
            key={o.quote_number ?? o.service_level}
            option={o}
            badges={badges[o.service_level]}
          />
        ))}
      </SimpleGrid>
      {ready && role === 'GUEST' && (
        <Box className="surface" p="lg" data-testid="login-prompt">
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="lg">
            <Stack gap="xs">
              <Text fw={600}>{t('request.guestResult.customerTitle')}</Text>
              <Text size="sm" c="dimmed">
                {t('request.guestResult.customerText')}
              </Text>
              <Button
                variant="light"
                w="fit-content"
                leftSection={<LogIn size={16} aria-hidden />}
                onClick={login}
                data-testid="guest-login"
              >
                {t('nav.login')}
              </Button>
            </Stack>
            <Stack gap="xs">
              <Text fw={600}>{t('request.guestResult.accountTitle')}</Text>
              <Text size="sm" c="dimmed">
                {t('request.guestResult.accountText')}
              </Text>
              <Button
                variant="default"
                w="fit-content"
                leftSection={<UserPlus size={16} aria-hidden />}
                onClick={register}
                data-testid="guest-register"
              >
                {t('request.guestResult.accountButton')}
              </Button>
            </Stack>
          </SimpleGrid>
        </Box>
      )}
    </Stack>
  );
}
