import { Fieldset, Loader, Select, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import { useEffect, useMemo } from 'react';
import { Controller, useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { usePickupDates, usePostcode } from '../../api/hooks';
import { datePickerA11y } from './datePickerA11y';
import type { FormValues } from './model';
import { useFieldError } from './formTools';

/** Postcode with town lookup: the town is filled from the API; a postcode with several
 *  places offers them as a choice. */
function PlaceFields({ prefix }: { prefix: 'pickup' | 'delivery' }) {
  const { t } = useTranslation();
  const { register, watch, setValue, control } = useFormContext<FormValues>();
  const error = useFieldError();
  const plz = watch(`${prefix}.plz`);
  const city = watch(`${prefix}.city`);
  const lookup = usePostcode(plz);
  const places = useMemo(() => lookup.data?.places ?? [], [lookup.data]);
  useEffect(() => {
    if (lookup.data && !places.includes(city)) {
      setValue(`${prefix}.city`, lookup.data.city, { shouldDirty: true });
    }
  }, [lookup.data, city, places, prefix, setValue]);
  const unknown = lookup.isError ? t('request.route.unknownPlz') : undefined;
  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }}>
      <TextInput
        label={t('request.route.plz')}
        required
        inputMode="numeric"
        maxLength={5}
        autoComplete="postal-code"
        {...register(`${prefix}.plz`)}
        error={error(`${prefix}.plz`) ?? unknown}
        rightSection={
          lookup.isFetching ? <Loader size="xs" aria-label={t('request.route.lookup')} /> : null
        }
        data-testid={`${prefix}-plz`}
      />
      {places.length > 1 ? (
        <Controller
          control={control}
          name={`${prefix}.city`}
          render={({ field }) => (
            <Select
              label={t('request.route.place')}
              data={places}
              value={field.value || null}
              onChange={(v) => field.onChange(v ?? '')}
              allowDeselect={false}
              data-testid={`${prefix}-city`}
            />
          )}
        />
      ) : (
        <TextInput
          label={t('request.route.place')}
          {...register(`${prefix}.city`)}
          data-testid={`${prefix}-city`}
        />
      )}
      <TextInput
        label={t('request.route.company')}
        description={t('common.optional')}
        {...register(`${prefix}.company`)}
      />
      <TextInput
        label={t('request.route.street')}
        description={t('common.optional')}
        {...register(`${prefix}.street`)}
        autoComplete="street-address"
      />
    </SimpleGrid>
  );
}

export function StepRoute() {
  const { t, i18n } = useTranslation();
  const { register, control, watch } = useFormContext<FormValues>();
  const error = useFieldError();
  const pickupPlz = watch('pickup.plz');
  const pickupDate = watch('pickup.date');
  const allowed = usePickupDates(pickupPlz);
  const days = new Set(allowed.data?.dates ?? []);
  return (
    <Stack>
      <Fieldset legend={t('request.route.pickup')}>
        <Stack>
          <PlaceFields prefix="pickup" />
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Controller
              control={control}
              name="pickup.date"
              render={({ field }) => (
                <DatePickerInput
                  {...datePickerA11y(t, i18n.language)}
                  label={t('request.route.date')}
                  description={t('request.route.dateHint')}
                  required
                  valueFormat="DD.MM.YYYY"
                  value={field.value || null}
                  onChange={(v) => field.onChange(typeof v === 'string' ? v : '')}
                  onBlur={field.onBlur}
                  // open the calendar on the first possible pickup month
                  defaultDate={allowed.data?.earliest}
                  minDate={allowed.data?.earliest}
                  maxDate={allowed.data?.latest}
                  excludeDate={(day) => allowed.data !== undefined && !days.has(day)}
                  error={error('pickup.date')}
                  data-testid="pickup-date"
                />
              )}
            />
            <TextInput
              label={t('request.route.window')}
              description={t('common.optional')}
              placeholder="08:00-12:00"
              {...register('pickup.timeWindow')}
              error={error('pickup.timeWindow')}
            />
          </SimpleGrid>
        </Stack>
      </Fieldset>
      <Fieldset legend={t('request.route.delivery')}>
        <Stack>
          <PlaceFields prefix="delivery" />
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            {(['date', 'deadline'] as const).map((name) => (
              <Controller
                key={name}
                control={control}
                name={`delivery.${name}`}
                render={({ field }) => (
                  <DatePickerInput
                    {...datePickerA11y(t, i18n.language)}
                    label={t(
                      name === 'date' ? 'request.route.deliveryDate' : 'request.route.deadline',
                    )}
                    description={t('common.optional')}
                    valueFormat="DD.MM.YYYY"
                    clearable
                    value={field.value || null}
                    onChange={(v) => field.onChange(typeof v === 'string' ? v : '')}
                    minDate={pickupDate || allowed.data?.earliest}
                    error={error(`delivery.${name}`)}
                  />
                )}
              />
            ))}
          </SimpleGrid>
        </Stack>
      </Fieldset>
      {allowed.data?.state && (
        <Text size="xs" c="dimmed">
          {allowed.data.state}
        </Text>
      )}
    </Stack>
  );
}
