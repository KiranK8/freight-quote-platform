import { Button, Group, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useCompany } from '../api/hooks';
import { useAuth } from '../auth/context';
import { usePageTitle } from '../components/usePageTitle';

export function HomePage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const company = useCompany();
  usePageTitle(t('home.title'), company.data?.name);
  const analyst = user.role === 'ANALYST' || user.role === 'ADMIN';
  return (
    <Stack gap="md" maw={720}>
      <Title order={1}>{t('home.title')}</Title>
      <Text size="lg">{t('home.lead')}</Text>
      <Group>
        {!analyst && (
          <Button component={Link} to="/request" size="md">
            {t('home.start')}
          </Button>
        )}
        {user.role === 'CUSTOMER' && (
          <Button component={Link} to="/quotes" variant="light" size="md">
            {t('home.myQuotes')}
          </Button>
        )}
        {analyst && (
          <Button component={Link} to="/analyst" size="md">
            {t('home.queue')}
          </Button>
        )}
      </Group>
    </Stack>
  );
}
