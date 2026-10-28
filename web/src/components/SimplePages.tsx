import { Button, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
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
  usePageTitle(t('pages.noAccess'));
  return (
    <Stack align="flex-start" data-testid="no-access">
      <Title order={1}>{t('pages.noAccess')}</Title>
      <Text>{t('pages.noAccessText')}</Text>
      <Button component={Link} to="/">
        {t('pages.home')}
      </Button>
    </Stack>
  );
}
