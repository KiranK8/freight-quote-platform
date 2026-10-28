import { Button, Group, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useAuth } from '../auth/context';
import { usePageTitle } from './usePageTitle';

export function NotFoundPage() {
  const { t } = useTranslation();
  usePageTitle(t('pages.notFound'));
  return (
    <Stack align="flex-start" data-testid="not-found">
      <Title order={1}>{t('pages.notFound')}</Title>
      <Text>{t('pages.notFoundText')}</Text>
      <Button component={Link} to="/">
        {t('pages.home')}
      </Button>
    </Stack>
  );
}

export function NoAccessPage() {
  const { t } = useTranslation();
  const { role, login } = useAuth();
  usePageTitle(t('pages.noAccess'));
  const guest = role === 'GUEST';
  return (
    <Stack align="flex-start" data-testid="no-access">
      <Title order={1}>{t('pages.noAccess')}</Title>
      <Text>{guest ? t('pages.loginNeeded') : t('pages.noAccessText')}</Text>
      <Group>
        {guest && (
          <Button onClick={login} data-testid="login-needed">
            {t('nav.login')}
          </Button>
        )}
        <Button component={Link} to="/" variant={guest ? 'light' : 'filled'}>
          {t('pages.home')}
        </Button>
      </Group>
    </Stack>
  );
}

/** Logged in, but an administrator has not linked the account to a customer yet. */
export function PendingPage() {
  const { t } = useTranslation();
  const { me } = useAuth();
  usePageTitle(t('pages.pending'));
  return (
    <Stack align="flex-start" data-testid="pending-account">
      <Title order={1}>{t('pages.pending')}</Title>
      <Text>{t('pages.pendingText', { email: me?.email ?? '' })}</Text>
      <Button component={Link} to="/" variant="light">
        {t('pages.home')}
      </Button>
    </Stack>
  );
}
