import { Badge, Divider, Group, Stack, Text, Title } from '@mantine/core';
import { ArrowRight, CalendarDays, Package, Truck } from 'lucide-react';
import { useFormContext, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useFormOptions } from '../../api/hooks';
import type { PreviewMeasures } from '../../api/types';
import { ChargeableWeightBars } from '../../components/ChargeableWeightBars';
import { RouteMap } from '../../graphics/lazy';
import { TruckFloor } from '../../graphics/TruckFloor';
import { formatDay } from '../../lib/dates';
import { formatNumber } from '../../lib/money';
import type { FormValues } from './model';

/** What has been entered so far, with the measures and route from the API. No price: the
 *  price exists only after the request was sent (the browser never calculates prices). */
export function RequestSummary({ preview }: { preview: PreviewMeasures | null }) {
  const { t, i18n } = useTranslation();
  const { control } = useFormContext<FormValues>();
  const v = useWatch({ control }) as FormValues;
  const options = useFormOptions();
  const lang = i18n.language;
  const en = lang.startsWith('en');
  const pack = (code: string) => {
    const p = options.data?.packaging.find((x) => x.code === code);
    return p ? (en ? p.name_en : p.name_de) : code;
  };
  const level = (code: string) => {
    const s = options.data?.service_levels.find((x) => x.code === code);
    return s ? (en ? s.name_en : s.name_de) : code;
  };
  const place = (p: { plz?: string; city?: string } | undefined) =>
    p?.plz ? `${p.plz} ${p.city ?? ''}`.trim() : '–';
  const goods = preview && preview.lines.length > 0 ? preview : null;
  return (
    <Stack gap="sm" data-testid="request-summary">
      <Title order={2} size="h4">
        {t('request.summary.title')}
      </Title>
      <Group gap={6} wrap="nowrap" align="flex-start">
        <Text size="sm" fw={600}>
          {place(v.pickup)}
        </Text>
        <ArrowRight size={16} aria-label={t('request.summary.to')} style={{ marginTop: 2 }} />
        <Text size="sm" fw={600}>
          {place(v.delivery)}
        </Text>
      </Group>
      {v.pickup?.date && (
        <Group gap={6}>
          <CalendarDays size={16} aria-hidden />
          <Text size="sm">{t('quote.pickupOn', { date: formatDay(v.pickup.date, lang) })}</Text>
        </Group>
      )}
      {preview?.route && <RouteMap route={preview.route} height={220} />}
      <Divider />
      <Group gap={6} align="flex-start" wrap="nowrap">
        <Package size={16} aria-hidden style={{ marginTop: 2, flex: 'none' }} />
        <Stack gap={2}>
          {(v.lines ?? []).map((l, i) => (
            <Text key={i} size="sm">
              {`${l.quantity || '?'} × ${pack(l.packaging)}`}
              {l.weight ? ` · ${formatNumber(l.weight, lang)} kg` : ''}
              {l.weight && l.weightMode === 'PER_UNIT' ? ` ${t('request.goods.perUnit')}` : ''}
            </Text>
          ))}
        </Stack>
      </Group>
      {goods ? (
        <Stack gap="xs" className="fade-in">
          <Group gap="xs">
            <Truck size={16} aria-hidden />
            <Text size="sm">{t('request.summary.type')}</Text>
            {goods.service_type ? (
              <Badge variant="light" data-testid="summary-type">
                {t(`request.types.${goods.service_type}`)}
              </Badge>
            ) : (
              <Badge color="orange" variant="light">
                {t('graphics.overTruck')}
              </Badge>
            )}
          </Group>
          {goods.chargeable_weight && <ChargeableWeightBars weight={goods.chargeable_weight} />}
          <TruckFloor lines={goods.lines} truckLdm={goods.truck_ldm} packagingName={pack} />
        </Stack>
      ) : (
        <Text size="sm" c="dimmed">
          {t('request.summary.goodsHint')}
        </Text>
      )}
      {(v.serviceLevels?.length ?? 0) > 0 && (
        <>
          <Divider />
          <Group gap={6}>
            {v.serviceLevels.map((c) => (
              <Badge key={c} variant="light" color="navy">
                {level(c)}
              </Badge>
            ))}
          </Group>
        </>
      )}
      <Text size="xs" c="dimmed">
        {t('request.summary.noPrice')}
      </Text>
    </Stack>
  );
}
