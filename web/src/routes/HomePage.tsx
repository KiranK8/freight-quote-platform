import { Button, Group, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useCompany } from '../api/hooks';
import { useAuth } from '../auth/context';
import { usePageTitle } from '../components/usePageTitle';

export function HomePage() {
  const { t } = useTranslation();
  const { role, pending } = useAuth();
  const company = useCompany();
  usePageTitle(t('home.title'), company.data?.name);
  const analyst = role === 'ANALYST' || role === 'ADMIN';
  return (
    <Stack gap="md" maw={720}>
      <Title order={1}>{t('home.title')}</Title>
      <Text size="lg">{t('home.lead')}</Text>
      {pending && (
        <Text data-testid="home-pending" fw={500}>
          {t('pages.pending')}
        </Text>
      )}
      <Group>
        {!analyst && !pending && (
          <Button component={Link} to="/request" size="md">
            {t('home.start')}
          </Button>
        )}
        {role === 'CUSTOMER' && !pending && (
          <Button component={Link} to="/quotes" variant="light" size="md">
            {t('home.myQuotes')}
          </Button>
        )}
        {analyst && (
          <Button component={Link} to="/analyst" size="md">
            {t('home.queue')}
          </Button>
        )}
        {role === 'ADMIN' && (
          <Button component={Link} to="/admin/users" variant="light" size="md">
            {t('nav.admin')}
          </Button>
        )}
      </Group>
    </Stack>
  );
}
