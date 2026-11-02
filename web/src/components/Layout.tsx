import {
  Anchor,
  Box,
  Burger,
  Button,
  Container,
  Drawer,
  Group,
  Menu,
  SegmentedControl,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
  UnstyledButton,
} from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import { ChevronDown, LogOut, Truck, UserRound } from 'lucide-react';
import { Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink, Outlet } from 'react-router';
import { useCompany } from '../api/hooks';
import { useAuth } from '../auth/context';
import { siteConfig } from '../siteConfig';
import { ApiStatusBanner } from './ApiStatusBanner';
import { PageSkeleton } from './Loading';

/** Sticky header (navigation by role, language, account menu), page, footer from the API. */
export function Layout() {
  const { t } = useTranslation();
  const { ready, role, me, pending, login, register, logout } = useAuth();
  const company = useCompany();
  const [drawer, { toggle, close }] = useDisclosure(false);
  const name = company.data?.name ?? '';
  const links = [
    { to: '/request', label: t('nav.request'), roles: ['CUSTOMER', 'GUEST'] },
    { to: '/quotes', label: t('nav.myQuotes'), roles: ['CUSTOMER'] },
    { to: '/analyst', label: t('nav.queue'), roles: ['ANALYST', 'ADMIN'] },
    { to: '/admin/users', label: t('nav.admin'), roles: ['ADMIN'] },
  ].filter((l) => l.roles.includes(role) && !(pending && l.to !== '/request'));
  const nav = (vertical: boolean) => (
    <nav aria-label={t('nav.main')}>
      <Box className={vertical ? 'nav nav-vertical' : 'nav'}>
        {links.map((l) => (
          <NavLink key={l.to} to={l.to} className="nav-link" onClick={close}>
            {l.label}
          </NavLink>
        ))}
      </Box>
    </nav>
  );
  return (
    <div className="page-frame">
      <a href="#main" className="skip-link">
        {t('app.skip')}
      </a>
      <header className="site-header">
        <ApiStatusBanner />
        <Container size="var(--fq-max-width)" className="site-header-inner">
          <Anchor component={Link} to="/" className="brand" underline="never">
            <span className="brand-mark" aria-hidden>
              <Truck size={20} strokeWidth={2} />
            </span>
            <span data-testid="company-name">{name}</span>
          </Anchor>
          <Box visibleFrom="md" style={{ flex: 1 }}>
            {nav(false)}
          </Box>
          <Group gap="sm" wrap="nowrap" ml="auto">
            <Box visibleFrom="sm">
              <LanguageSwitch />
            </Box>
            {!ready ? (
              <Skeleton height={36} width={110} radius="sm" aria-hidden />
            ) : role === 'GUEST' ? (
              <>
                <Button size="sm" onClick={login} data-testid="login">
                  {t('nav.login')}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  color="gray.0"
                  onClick={register}
                  data-testid="register"
                  visibleFrom="sm"
                >
                  {t('nav.register')}
                </Button>
              </>
            ) : (
              <Menu position="bottom-end" width={220} shadow="md">
                <Menu.Target>
                  <UnstyledButton className="account-button" data-testid="account-menu">
                    <UserRound size={18} aria-hidden />
                    <Text component="span" size="sm" data-testid="user-name" visibleFrom="sm">
                      {me?.name ?? me?.email}
                    </Text>
                    <span className="visually-hidden">{t('nav.account')}</span>
                    <ChevronDown size={16} aria-hidden />
                  </UnstyledButton>
                </Menu.Target>
                <Menu.Dropdown>
                  <Menu.Label>{me?.email}</Menu.Label>
                  {me?.customer_id && (
                    <Menu.Label>
                      {t('nav.customerNo', { no: me.customer_id, name: me.customer_name ?? '' })}
                    </Menu.Label>
                  )}
                  <Menu.Divider />
                  <Menu.Item
                    leftSection={<LogOut size={16} aria-hidden />}
                    onClick={logout}
                    data-testid="logout"
                  >
                    {t('nav.logout')}
                  </Menu.Item>
                </Menu.Dropdown>
              </Menu>
            )}
            <Burger
              opened={drawer}
              onClick={toggle}
              hiddenFrom="md"
              color="white"
              size="sm"
              aria-label={t('nav.menu')}
              data-testid="nav-burger"
            />
          </Group>
        </Container>
      </header>
      <Drawer
        opened={drawer}
        onClose={close}
        title={name}
        position="right"
        size="xs"
        hiddenFrom="md"
      >
        <Stack gap="lg">
          {nav(true)}
          <LanguageSwitch />
          {role === 'GUEST' && (
            <Button variant="light" onClick={register}>
              {t('nav.register')}
            </Button>
          )}
        </Stack>
      </Drawer>
      <main id="main" tabIndex={-1} className="site-main">
        <Container size="var(--fq-max-width)" py="lg">
          <Suspense fallback={<PageSkeleton />}>
            <Outlet />
          </Suspense>
        </Container>
      </main>
      <Footer />
    </div>
  );
}

function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  return (
    <SegmentedControl
      size="xs"
      className="language-switch"
      aria-label={t('nav.language')}
      value={i18n.language.startsWith('en') ? 'en' : 'de'}
      onChange={(lng) => void i18n.changeLanguage(lng)}
      data={[
        { value: 'de', label: 'DE' },
        { value: 'en', label: 'EN' },
      ]}
    />
  );
}

/** Address, register and VAT id come from the API (ref.company_profile), never from code. */
function Footer() {
  const { t } = useTranslation();
  const c = useCompany().data;
  const register = [c?.register_court, c?.register_no].filter(Boolean).join(' ');
  return (
    <footer className="site-footer">
      <Container size="var(--fq-max-width)" py="xl">
        <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="lg">
          <Stack gap={4}>
            <Text fw={600} c="white" data-testid="footer-company">
              {c?.name}
            </Text>
            {c?.street && <Text size="sm">{c.street}</Text>}
            {(c?.plz || c?.city) && <Text size="sm">{`${c?.plz ?? ''} ${c?.city ?? ''}`}</Text>}
            {c?.phone && <Text size="sm">{c.phone}</Text>}
            {c?.email && <Text size="sm">{c.email}</Text>}
          </Stack>
          <Stack gap={4}>
            {register && (
              <Text size="sm" data-testid="footer-register">
                {t('legal.register')}: {register}
              </Text>
            )}
          </Stack>
          {siteConfig.show_legal_links && (
            <Stack gap={4} component="nav" aria-label={t('footer.legal')} data-testid="legal-links">
              <Anchor component={NavLink} to="/impressum" size="sm" className="footer-link">
                {t('footer.impressum')}
              </Anchor>
              <Anchor component={NavLink} to="/datenschutz" size="sm" className="footer-link">
                {t('footer.privacy')}
              </Anchor>
              <Anchor component={NavLink} to="/agb" size="sm" className="footer-link">
                {t('footer.terms')}
              </Anchor>
            </Stack>
          )}
        </SimpleGrid>
      </Container>
    </footer>
  );
}
