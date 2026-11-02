import { Accordion, Box, Button, Group, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import {
  BadgeEuro,
  CalendarCheck,
  CheckCircle2,
  Clock,
  Fuel,
  Gauge,
  ListChecks,
  MapPin,
  MousePointerClick,
  PackagePlus,
  Route,
  Scale,
  Send,
  Truck,
  Zap,
} from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { useFormOptions, usePickupDates, useTerms } from '../api/hooks';
import type { FormOptions } from '../api/types';
import { useAuth } from '../auth/context';
import { LocationField, type Location } from '../components/LocationField';
import { usePageTitle } from '../components/usePageTitle';
import { datePickerA11y } from '../features/request/datePickerA11y';
import { RouteIllustration } from '../graphics/Illustrations';
import { formatNumber } from '../lib/money';
import { offeredLevels } from '../siteConfig';

const LEVEL_ICONS: Record<string, React.ReactNode> = {
  STANDARD: <Truck size={24} aria-hidden />,
  EXPRESS: <Zap size={24} aria-hidden />,
  FIXED_DAY: <CalendarCheck size={24} aria-hidden />,
  FIXED_TIME: <Clock size={24} aria-hidden />,
};

export function HomePage() {
  const { t } = useTranslation();
  const { ready, role, pending } = useAuth();
  usePageTitle(t('home.pageTitle'));
  const analyst = role === 'ANALYST' || role === 'ADMIN';
  const options = useFormOptions();
  return (
    <Stack gap={48}>
      <section className="hero" aria-labelledby="hero-title">
        <Box className="hero-route">
          <RouteIllustration size={420} />
        </Box>
        <SimpleGrid cols={{ base: 1, md: analyst ? 1 : 2 }} spacing="xl" pos="relative">
          <Stack gap="md" justify="center">
            <h1 id="hero-title" className="hero-title">
              {t('home.title')}
            </h1>
            <Text className="hero-lead">{t('home.lead')}</Text>
            {pending && (
              <Text data-testid="home-pending" fw={600} c="white">
                {t('pages.pending')}
              </Text>
            )}
            <Group mih={36}>
              {ready && role === 'CUSTOMER' && !pending && (
                <Button component={Link} to="/quotes" variant="white" color="navy">
                  {t('home.myQuotes')}
                </Button>
              )}
              {ready && analyst && (
                <Button component={Link} to="/analyst" variant="white" color="navy">
                  {t('home.queue')}
                </Button>
              )}
              {ready && role === 'ADMIN' && (
                <Button component={Link} to="/admin/users" variant="outline" color="gray.0">
                  {t('nav.admin')}
                </Button>
              )}
            </Group>
          </Stack>
          {!analyst && <QuickStart />}
        </SimpleGrid>
      </section>

      <section aria-labelledby="how-title">
        <Text className="eyebrow">{t('home.how.eyebrow')}</Text>
        <Title order={2} id="how-title" mb="md">
          {t('home.how.title')}
        </Title>
        <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="md">
          {(
            [
              ['1', <MapPin key="i" size={24} aria-hidden />],
              ['2', <ListChecks key="i" size={24} aria-hidden />],
              ['3', <MousePointerClick key="i" size={24} aria-hidden />],
            ] as const
          ).map(([n, icon]) => (
            <Box key={n} className="surface" p="md">
              <Group gap="sm" mb="xs" wrap="nowrap">
                <span className="icon-tile">{icon}</span>
                <Text fw={600}>
                  {n}. {t(`home.how.step${n}`)}
                </Text>
              </Group>
              <Text size="sm" c="dimmed">
                {t(`home.how.step${n}Text`)}
              </Text>
            </Box>
          ))}
        </SimpleGrid>
      </section>

      <section aria-labelledby="levels-title">
        <Text className="eyebrow">{t('home.levels.eyebrow')}</Text>
        <Title order={2} id="levels-title" mb="md">
          {t('home.levels.title')}
        </Title>
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md" data-testid="service-levels">
          {offeredLevels(options.data?.service_levels ?? [], (l) => l.code).map((level) => (
            <ServiceLevelCard key={level.code} level={level} />
          ))}
        </SimpleGrid>
      </section>

      <section aria-labelledby="factors-title">
        <Text className="eyebrow">{t('home.factors.eyebrow')}</Text>
        <Title order={2} id="factors-title" mb="md">
          {t('home.factors.title')}
        </Title>
        <SimpleGrid cols={{ base: 1, sm: 2, md: 5 }} spacing="md">
          {(
            [
              ['route', <Route key="i" size={22} aria-hidden />],
              ['weight', <Scale key="i" size={22} aria-hidden />],
              ['level', <Gauge key="i" size={22} aria-hidden />],
              ['extras', <PackagePlus key="i" size={22} aria-hidden />],
              ['surcharges', <Fuel key="i" size={22} aria-hidden />],
            ] as const
          ).map(([key, icon]) => (
            <Box key={key} className="surface" p="md">
              <span className="icon-tile teal">{icon}</span>
              <Text fw={600} mt="sm">
                {t(`home.factors.${key}`)}
              </Text>
              <Text size="sm" c="dimmed">
                {t(`home.factors.${key}Text`)}
              </Text>
            </Box>
          ))}
        </SimpleGrid>
      </section>

      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
        <section aria-labelledby="trust-title">
          <Title order={2} id="trust-title" mb="md">
            {t('home.trust.title')}
          </Title>
          <TrustPoints options={options.data} />
        </section>
        <section aria-labelledby="faq-title">
          <Title order={2} id="faq-title" mb="md">
            {t('home.faq.title')}
          </Title>
          <Faq options={options.data} />
        </section>
      </SimpleGrid>
    </Stack>
  );
}

/** Pickup and delivery postcode and day; opens the request form with them filled in. */
function QuickStart() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const [pickup, setPickup] = useState<Location | null>(null);
  const [delivery, setDelivery] = useState<Location | null>(null);
  const [tried, setTried] = useState(false);
  const [date, setDate] = useState<string | null>(null);
  const allowed = usePickupDates(pickup?.plz ?? '');
  const days = new Set(allowed.data?.dates ?? []);
  const missing = (v: Location | null) => (tried && !v ? t('errors.location') : undefined);
  const start = (e: React.FormEvent) => {
    e.preventDefault();
    setTried(true);
    // both places must be chosen from the suggestions (Germany only)
    if (!pickup || !delivery) return;
    const query = new URLSearchParams({
      pickup: pickup.plz,
      pickupCity: pickup.city,
      delivery: delivery.plz,
      deliveryCity: delivery.city,
    });
    if (date) query.set('date', date);
    navigate(`/request${query.size ? `?${query}` : ''}`);
  };
  return (
    <Box
      component="form"
      onSubmit={start}
      className="surface"
      p="lg"
      c="var(--fq-text)"
      aria-labelledby="quick-title"
      data-testid="quick-start"
    >
      <Title order={2} size="h3" id="quick-title" mb="sm">
        {t('home.quick.title')}
      </Title>
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
          <LocationField
            label={t('home.quick.pickup')}
            value={pickup}
            onChange={setPickup}
            error={missing(pickup)}
            testId="quick-pickup"
          />
          <LocationField
            label={t('home.quick.delivery')}
            value={delivery}
            onChange={setDelivery}
            error={missing(delivery)}
            testId="quick-delivery"
          />
        </SimpleGrid>
        <DatePickerInput
          {...datePickerA11y(t, i18n.language)}
          label={t('home.quick.date')}
          valueFormat="DD.MM.YYYY"
          clearable
          value={date}
          onChange={(v) => setDate(typeof v === 'string' ? v : null)}
          defaultDate={allowed.data?.earliest}
          minDate={allowed.data?.earliest}
          maxDate={allowed.data?.latest}
          excludeDate={(day) => allowed.data !== undefined && !days.has(day)}
          data-testid="quick-date"
        />
        <Button
          type="submit"
          size="md"
          rightSection={<Send size={18} aria-hidden />}
          data-testid="quick-go"
        >
          {t('home.quick.go')}
        </Button>
        <Text size="xs" c="dimmed">
          {t('home.quick.note')}
        </Text>
      </Stack>
    </Box>
  );
}

function ServiceLevelCard({ level }: { level: FormOptions['service_levels'][number] }) {
  const { t, i18n } = useTranslation();
  const days = level.transit_days ?? null;
  return (
    <Box className="surface lift" p="md" data-testid={`level-${level.code}`}>
      <span className="icon-tile">
        {LEVEL_ICONS[level.code] ?? <Truck size={24} aria-hidden />}
      </span>
      <Text fw={600} mt="sm">
        {i18n.language.startsWith('en') ? level.name_en : level.name_de}
      </Text>
      <Text size="sm" c="dimmed">
        {t(`home.levels.${level.code}`, {
          defaultValue: '',
          from: days ? (days - 1) * 24 : '',
          to: days ? days * 24 : '',
        })}
      </Text>
    </Box>
  );
}

function TrustPoints({ options }: { options: FormOptions | undefined }) {
  const { t, i18n } = useTranslation();
  const points = [
    t('home.trust.priceList'),
    t('home.trust.vat'),
    options?.quote_validity_days
      ? t('home.trust.valid', { count: options.quote_validity_days })
      : null,
    t('home.trust.free'),
    options?.review_target_hours
      ? t('home.trust.checked', {
          hours: formatNumber(options.review_target_hours, i18n.language),
        })
      : null,
  ].filter(Boolean);
  return (
    <Stack gap="sm" component="ul" p={0} m={0} style={{ listStyle: 'none' }} data-testid="trust">
      {points.map((p) => (
        <Group key={p} component="li" gap="sm" wrap="nowrap" align="flex-start">
          <CheckCircle2
            size={22}
            color="var(--fq-success-text)"
            aria-hidden
            style={{ flex: 'none' }}
          />
          <Text>{p}</Text>
        </Group>
      ))}
      <Group component="li" gap="sm" wrap="nowrap" align="flex-start">
        <BadgeEuro size={22} color="var(--fq-primary)" aria-hidden style={{ flex: 'none' }} />
        <Text c="dimmed" size="sm">
          {t('home.trust.noPayment')}
        </Text>
      </Group>
    </Stack>
  );
}

function Faq({ options }: { options: FormOptions | undefined }) {
  const { t, i18n } = useTranslation();
  const terms = useTerms(i18n.language.startsWith('en') ? 'en' : 'de');
  const limit = (type: string) => options?.service_types.find((s) => s.service_type === type);
  const groupage = limit('GROUPAGE');
  const partLoad = limit('PART_LOAD');
  const n = (v: string | number | null | undefined, digits = 0) =>
    formatNumber(v, i18n.language, digits);
  // the quote term about differing shipment data, as the API states it
  const dataTerm = terms.data?.terms.find((x) => x.no === 2)?.text;
  const items = [
    ['price', t('home.faq.priceA')],
    ['chargeable', t('home.faq.chargeableA')],
    groupage && partLoad
      ? [
          'types',
          t('home.faq.typesA', {
            groupageKg: n(groupage.max_chargeable_kg),
            groupageLdm: n(groupage.max_ldm, 1),
            partLoadKg: n(partLoad.max_chargeable_kg),
          }),
        ]
      : null,
    options?.quote_validity_days
      ? ['valid', t('home.faq.validA', { count: options.quote_validity_days })]
      : null,
    options?.review_target_hours
      ? ['checked', t('home.faq.checkedA', { hours: n(options.review_target_hours) })]
      : null,
    ['binding', t('home.faq.bindingA')],
    dataTerm ? ['differ', dataTerm] : null,
  ].filter((x): x is string[] => x !== null);
  return (
    <Accordion variant="separated" radius="md" data-testid="faq">
      {items.map(([key, answer]) => (
        <Accordion.Item key={key} value={key as string}>
          <Accordion.Control>{t(`home.faq.${key}Q`)}</Accordion.Control>
          <Accordion.Panel>
            <Text size="sm">{answer}</Text>
          </Accordion.Panel>
        </Accordion.Item>
      ))}
    </Accordion>
  );
}
