import { Anchor, AppShell, Button, Container, Group, SegmentedControl, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Suspense } from 'react';
import { NavLink, Outlet } from 'react-router';
import { useCompany } from '../api/hooks';
import { useAuth } from '../auth/context';
import { ApiStatusBanner } from './ApiStatusBanner';
import { Loading } from './Loading';

/** Header, navigation by role, language switch, login/logout, footer with the legal pages. */
export function Layout() {
  const { t, i18n } = useTranslation();
  const { role, me, pending, login, register, logout } = useAuth();
  const company = useCompany();
  const name = company.data?.name ?? '';
  const links = [
    { to: '/request', label: t('nav.request'), roles: ['CUSTOMER', 'GUEST'] },
    { to: '/quotes', label: t('nav.myQuotes'), roles: ['CUSTOMER'] },
    { to: '/analyst', label: t('nav.queue'), roles: ['ANALYST', 'ADMIN'] },
    { to: '/admin/users', label: t('nav.admin'), roles: ['ADMIN'] },
  ].filter((l) => l.roles.includes(role) && !(pending && l.to !== '/request'));
  return (
    <AppShell header={{ height: { base: 'auto' } }} padding={0}>
      <a href="#main" className="skip-link">
        {t('app.skip')}
      </a>
      <AppShell.Header pos="static" withBorder>
        <ApiStatusBanner />
        <Container size="lg" py="xs">
          <Group justify="space-between" wrap="wrap" gap="xs">
            <Anchor component={NavLink} to="/" fw={700} size="lg" c="dark" underline="never">
              <span data-testid="company-name">{name}</span>
            </Anchor>
            <nav aria-label={t('nav.home')}>
              <Group gap="md" wrap="wrap">
                {links.map((l) => (
                  <Anchor key={l.to} component={NavLink} to={l.to}>
                    {l.label}
                  </Anchor>
                ))}
              </Group>
            </nav>
            <Group gap="xs" wrap="wrap">
              <SegmentedControl
                size="xs"
                aria-label={t('nav.language')}
                value={i18n.language.startsWith('en') ? 'en' : 'de'}
                onChange={(lng) => void i18n.changeLanguage(lng)}
                data={[
                  { value: 'de', label: 'DE' },
                  { value: 'en', label: 'EN' },
                ]}
              />
              {role === 'GUEST' ? (
                <>
                  <Button size="xs" onClick={login} data-testid="login">
                    {t('nav.login')}
                  </Button>
                  <Button size="xs" variant="light" onClick={register} data-testid="register">
                    {t('nav.register')}
                  </Button>
                </>
              ) : (
                <>
                  <Text size="sm" data-testid="user-name">
                    {me?.name ?? me?.email}
                  </Text>
                  <Button size="xs" variant="light" onClick={logout} data-testid="logout">
                    {t('nav.logout')}
                  </Button>
                </>
              )}
            </Group>
          </Group>
        </Container>
      </AppShell.Header>
      <AppShell.Main>
        <Container size="lg" py="lg" id="main" component="main" tabIndex={-1}>
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </Container>
      </AppShell.Main>
      <Container size="lg" component="footer" py="md" className="footer">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Text size="sm" c="dimmed">
            {company.data
              ? `${company.data.name} · ${company.data.street ?? ''} · ${company.data.plz ?? ''} ${company.data.city ?? ''}`
              : ''}
          </Text>
          <Group gap="md">
            <Anchor component={NavLink} to="/impressum" size="sm">
              {t('footer.impressum')}
            </Anchor>
            <Anchor component={NavLink} to="/datenschutz" size="sm">
              {t('footer.privacy')}
            </Anchor>
            <Anchor component={NavLink} to="/agb" size="sm">
              {t('footer.terms')}
            </Anchor>
          </Group>
        </Group>
      </Container>
    </AppShell>
  );
}
