import {
  Box,
  Checkbox,
  Group,
  NumberInput,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  CalendarCheck,
  Clock,
  PhoneCall,
  Repeat,
  ShieldCheck,
  Snowflake,
  Truck,
  TriangleAlert,
  Zap,
} from 'lucide-react';
import { Controller, useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useFormOptions } from '../../api/hooks';
import { offeredLevels } from '../../siteConfig';
import { datePickerA11y } from './datePickerA11y';
import type { FormValues } from './model';
import { asPath, useFieldError } from './formTools';

const EXTRA_FIELDS: Record<string, keyof FormValues['extras']> = {
  TAIL_LIFT_PICKUP: 'tail_lift_pickup',
  TAIL_LIFT_DELIVERY: 'tail_lift_delivery',
  AVIS: 'avis',
  PALLET_EXCHANGE: 'pallet_exchange',
};

const ICON = { size: 22, 'aria-hidden': true } as const;
const EXTRA_ICONS: Record<string, React.ReactNode> = {
  TAIL_LIFT_PICKUP: <ArrowUpFromLine {...ICON} />,
  TAIL_LIFT_DELIVERY: <ArrowDownToLine {...ICON} />,
  AVIS: <PhoneCall {...ICON} />,
  PALLET_EXCHANGE: <Repeat {...ICON} />,
  dedicatedTruck: <Truck {...ICON} />,
  temperatureControlled: <Snowflake {...ICON} />,
  adr: <TriangleAlert {...ICON} />,
  insurance: <ShieldCheck {...ICON} />,
};
const LEVEL_ICONS: Record<string, React.ReactNode> = {
  STANDARD: <Truck {...ICON} />,
  EXPRESS: <Zap {...ICON} />,
  FIXED_DAY: <CalendarCheck {...ICON} />,
  FIXED_TIME: <Clock {...ICON} />,
};

/** A whole card that switches one extra on and off; the switch inside carries the name
 *  (screen readers, keyboard, tests). A click on the card's head toggles it too - not a
 *  <label> around the switch, which has its own label (a click would toggle twice). */
function ToggleCard({
  name,
  label,
  description,
  icon,
  children,
}: {
  name: string;
  label: string;
  description?: string;
  icon: React.ReactNode;
  children?: React.ReactNode;
}) {
  const { control } = useFormContext<FormValues>();
  const id = `extra-${name.replace(/\W/g, '-')}`;
  return (
    <Controller
      control={control}
      name={asPath(name)}
      render={({ field }) => (
        <Box className="choice-card" data-checked={!!field.value} component="div" data-testid={id}>
          <Stack gap="xs" w="100%">
            <Group
              gap="sm"
              wrap="nowrap"
              align="flex-start"
              style={{ cursor: 'pointer' }}
              onClick={(e) => {
                if (!(e.target as HTMLElement).closest('.mantine-Switch-root'))
                  field.onChange(!field.value);
              }}
            >
              <span className="icon-tile">{icon}</span>
              <Stack gap={0} style={{ flex: 1 }}>
                <Text size="sm" fw={600}>
                  {label}
                </Text>
                {description && (
                  <Text size="xs" c="dimmed" id={`${id}-desc`}>
                    {description}
                  </Text>
                )}
              </Stack>
              <Switch
                id={id}
                aria-label={label}
                aria-describedby={description ? `${id}-desc` : undefined}
                checked={!!field.value}
                onChange={(e) => field.onChange(e.currentTarget.checked)}
              />
            </Group>
            {field.value && children}
          </Stack>
        </Box>
      )}
    />
  );
}

export function StepService() {
  const { t, i18n } = useTranslation();
  const { control, register, watch } = useFormContext<FormValues>();
  const error = useFieldError();
  const options = useFormOptions();
  const en = i18n.language.startsWith('en');
  const levels = watch('serviceLevels');
  const pickupDate = watch('pickup.date');
  const fixed = levels.includes('FIXED_DAY') || levels.includes('FIXED_TIME');
  const transit = (days: number | null | undefined, code: string) =>
    t(`home.levels.${code}`, {
      defaultValue: '',
      from: days ? (days - 1) * 24 : '',
      to: days ? days * 24 : '',
    });
  return (
    <Stack gap="lg">
      <Controller
        control={control}
        name="serviceLevels"
        render={({ field }) => (
          <Checkbox.Group
            label={t('request.service.compare')}
            description={t('request.service.compareHint')}
            value={field.value}
            onChange={(v) => field.onChange(v.includes('STANDARD') ? v : ['STANDARD', ...v])}
            error={error('serviceLevels')}
          >
            <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="xs" mt="xs">
              {offeredLevels(options.data?.service_levels ?? [], (s) => s.code).map((s) => (
                <Checkbox.Card
                  key={s.code}
                  value={s.code}
                  className="choice-card"
                  data-checked={field.value.includes(s.code)}
                  disabled={s.code === 'STANDARD'}
                  data-testid={`level-${s.code}`}
                >
                  <Group gap="sm" wrap="nowrap" align="flex-start" w="100%">
                    <span className="icon-tile">{LEVEL_ICONS[s.code]}</span>
                    <Stack gap={0} style={{ flex: 1 }}>
                      <Text size="sm" fw={600}>
                        {en ? s.name_en : s.name_de}
                      </Text>
                      <Text size="xs" c="dimmed">
                        {transit(s.transit_days, s.code)}
                      </Text>
                    </Stack>
                    <Checkbox.Indicator />
                  </Group>
                </Checkbox.Card>
              ))}
            </SimpleGrid>
          </Checkbox.Group>
        )}
      />
      {fixed && (
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Controller
            control={control}
            name="fixedDate"
            render={({ field }) => (
              <DatePickerInput
                {...datePickerA11y(t, i18n.language)}
                label={t('request.service.fixedDate')}
                required
                valueFormat="DD.MM.YYYY"
                value={field.value || null}
                onChange={(v) => field.onChange(typeof v === 'string' ? v : '')}
                minDate={pickupDate || undefined}
                error={error('fixedDate')}
                data-testid="fixed-date"
              />
            )}
          />
          {levels.includes('FIXED_TIME') && (
            <TextInput
              label={t('request.service.fixedTime')}
              required
              placeholder="10:00"
              {...register('fixedTime')}
              error={error('fixedTime')}
            />
          )}
        </SimpleGrid>
      )}
      <Box component="fieldset" p={0} m={0} style={{ border: 0 }}>
        <Title order={3} size="h4" component="legend" mb="xs">
          {t('request.service.extras')}
        </Title>
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="xs">
          {(options.data?.extras ?? []).map((x) => {
            const key = EXTRA_FIELDS[x.code];
            // the website's own wording where the API's name alone is unclear (Avis)
            const label = t(`request.service.extraLabels.${x.code}`, {
              defaultValue: en ? x.name_en : x.name_de,
            });
            return key ? (
              <ToggleCard
                key={x.code}
                name={`extras.${key}`}
                label={label}
                description={t(`request.service.extraHints.${x.code}`, { defaultValue: '' })}
                icon={EXTRA_ICONS[x.code]}
              />
            ) : null;
          })}
          <ToggleCard
            name="dedicatedTruck"
            label={t('request.service.dedicatedTruck')}
            description={t('request.service.dedicatedHint')}
            icon={EXTRA_ICONS.dedicatedTruck}
          />
          <ToggleCard
            name="temperatureControlled"
            label={t('request.service.temperature')}
            description={t('request.service.temperatureHint')}
            icon={EXTRA_ICONS.temperatureControlled}
          />
          <ToggleCard
            name="adr"
            label={t('request.service.adr')}
            description={t('request.service.adrHint')}
            icon={EXTRA_ICONS.adr}
          >
            <TextInput
              label={t('request.service.unNumbers')}
              placeholder="1203, 1993"
              required
              {...register('unNumbers')}
              error={error('unNumbers')}
            />
          </ToggleCard>
          <ToggleCard
            name="insurance"
            label={t('request.service.insurance')}
            description={t('request.service.insuranceHint')}
            icon={EXTRA_ICONS.insurance}
          >
            <Controller
              control={control}
              name="goodsValue"
              render={({ field }) => (
                <NumberInput
                  label={t('request.service.goodsValue')}
                  required
                  min={0}
                  thousandSeparator={en ? ',' : '.'}
                  decimalSeparator={en ? '.' : ','}
                  value={field.value}
                  onChange={(v) => field.onChange(v === '' ? '' : Number(v))}
                  error={error('goodsValue')}
                  ref={field.ref}
                />
              )}
            />
          </ToggleCard>
        </SimpleGrid>
      </Box>
      <Textarea
        label={t('request.service.notes')}
        description={t('common.optional')}
        autosize
        minRows={2}
        {...register('notes')}
      />
    </Stack>
  );
}
