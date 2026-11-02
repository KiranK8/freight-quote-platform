import { Box, Group, SegmentedControl, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { Fuel, Gauge, PackagePlus, Route, Scale } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useFormOptions, usePreviewMeasures } from '../../api/hooks';
import type { Line, PreviewMeasuresBody, QuoteDetail } from '../../api/types';
import { ChargeableWeightBars } from '../../components/ChargeableWeightBars';
import { RouteMap } from '../../graphics/lazy';
import { TruckFloor } from '../../graphics/TruckFloor';
import { formatMoney, formatNumber } from '../../lib/money';

const SURCHARGES = ['DIESEL', 'TOLL'];

/** The lines of an option grouped by the five factors of the home page. Every amount is a
 *  line exactly as the API sent it; nothing is added up here. */
function group(lines: Line[], levels: string[]) {
  const route = lines.filter((l) => l.charge_code.startsWith('BASE'));
  const level = lines.filter((l) => levels.includes(l.charge_code));
  const surcharges = lines.filter((l) => SURCHARGES.includes(l.charge_code));
  const extras = lines.filter(
    (l) => !route.includes(l) && !level.includes(l) && !surcharges.includes(l),
  );
  return { route, level, extras, surcharges };
}

/** "Why this price?": route and zone, chargeable weight, service level, extras, diesel and
 *  toll - with the route map and the truck floor of the goods (measures from the API). */
export function WhyPrice({ options }: { options: QuoteDetail[] }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const formOptions = useFormOptions();
  const priced = options.filter((o) => o.gross_eur !== null && o.gross_eur !== undefined);
  const [chosen, setChosen] = useState<string | null>(null);
  const first = options[0];
  const option = priced.find((o) => o.service_level === chosen) ?? priced[0];
  const body = useMemo<PreviewMeasuresBody | null>(() => {
    if (!first) return null;
    return {
      lines: (first.goods ?? []).map((g) => ({
        quantity: g.quantity,
        packaging: g.packaging,
        length_cm: g.length_cm,
        width_cm: g.width_cm,
        height_cm: g.height_cm,
        total_weight_kg: g.total_weight_kg,
        stackable: g.stackable,
      })),
      pickup_plz: first.pickup_plz,
      delivery_plz: first.delivery_plz,
    };
  }, [first]);
  const preview = usePreviewMeasures(body);
  if (!first) return null;
  const levelCodes = (formOptions.data?.service_levels ?? []).map((s) => s.code);
  const levelName = (code: string) => {
    const s = formOptions.data?.service_levels.find((x) => x.code === code);
    return s ? (lang.startsWith('en') ? s.name_en : s.name_de) : code;
  };
  const packName = (code: string) => {
    const p = formOptions.data?.packaging.find((x) => x.code === code);
    return p ? (lang.startsWith('en') ? p.name_en : p.name_de) : code;
  };
  const groups = option ? group(option.lines, levelCodes) : null;
  const lineList = (lines: Line[], empty: string) =>
    lines.length ? (
      lines.map((l, i) => (
        <Group key={`${l.charge_code}-${i}`} justify="space-between" gap="xs" wrap="nowrap">
          <Text size="sm">{l.description}</Text>
          <Text size="sm" className="amount">
            {formatMoney(l.amount, lang)}
          </Text>
        </Group>
      ))
    ) : (
      <Text size="sm" c="dimmed">
        {empty}
      </Text>
    );
  const factor = (icon: React.ReactNode, title: string, children: React.ReactNode) => (
    <Box className="surface" p="md" style={{ boxShadow: 'none' }}>
      <Group gap="xs" mb="xs" wrap="nowrap">
        <span className="icon-tile teal" style={{ width: 32, height: 32 }}>
          {icon}
        </span>
        <Text fw={600}>{title}</Text>
      </Group>
      <Stack gap={4}>{children}</Stack>
    </Box>
  );
  const route = preview.data?.route;
  return (
    <Box component="section" aria-labelledby="why-title" data-testid="why-price">
      <Group justify="space-between" mb="sm" wrap="wrap">
        <Title order={2} size="h3" id="why-title">
          {t('quote.why.title')}
        </Title>
        {priced.length > 1 && (
          <SegmentedControl
            size="xs"
            aria-label={t('quote.why.option')}
            value={option?.service_level ?? ''}
            onChange={setChosen}
            data={priced.map((o) => ({
              value: o.service_level,
              label: levelName(o.service_level),
            }))}
          />
        )}
      </Group>
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
        <Stack gap="md">
          {factor(
            <Route size={18} aria-hidden />,
            t('home.factors.route'),
            <>
              {route && (
                <Text size="sm" data-testid="why-km">
                  {t('quote.why.km', { km: formatNumber(route.road_km, lang) })}
                </Text>
              )}
              {groups && lineList(groups.route, '')}
            </>,
          )}
          {factor(
            <Scale size={18} aria-hidden />,
            t('home.factors.weight'),
            first.chargeable_weight ? (
              <ChargeableWeightBars weight={first.chargeable_weight} />
            ) : (
              <Text size="sm">{formatNumber(first.chargeable_weight_kg, lang)} kg</Text>
            ),
          )}
          {groups &&
            factor(
              <Gauge size={18} aria-hidden />,
              `${t('home.factors.level')}: ${levelName(option!.service_level)}`,
              lineList(groups.level, t('quote.why.noLevelCharge')),
            )}
          {groups &&
            factor(
              <PackagePlus size={18} aria-hidden />,
              t('home.factors.extras'),
              lineList(groups.extras, t('quote.why.noExtras')),
            )}
          {groups &&
            factor(
              <Fuel size={18} aria-hidden />,
              t('home.factors.surcharges'),
              lineList(groups.surcharges, ''),
            )}
        </Stack>
        <Stack gap="md">
          {route && (
            <Box className="surface" p="md" style={{ boxShadow: 'none' }}>
              <RouteMap route={route} height={300} />
            </Box>
          )}
          {preview.data && preview.data.lines.length > 0 && (
            <Box className="surface" p="md" style={{ boxShadow: 'none' }}>
              <TruckFloor
                lines={preview.data.lines}
                truckLdm={preview.data.truck_ldm}
                packagingName={packName}
              />
            </Box>
          )}
        </Stack>
      </SimpleGrid>
    </Box>
  );
}
