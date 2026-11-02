import { Fieldset, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import { Controller, useFormContext, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { usePickupDates } from '../../api/hooks';
import { LocationField } from '../../components/LocationField';
import { datePickerA11y } from './datePickerA11y';
import type { FormValues } from './model';
import { useFieldError } from './formTools';

/** "Postcode or city" (one combobox, decision 132) fills postcode and place together;
 *  company and street are optional. */
function PlaceFields({ prefix }: { prefix: 'pickup' | 'delivery' }) {
  const { t } = useTranslation();
  const { register, setValue, control } = useFormContext<FormValues>();
  const error = useFieldError();
  const city = useWatch({ control, name: `${prefix}.city` });
  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }}>
      <Controller
        control={control}
        name={`${prefix}.plz`}
        render={({ field }) => (
          <LocationField
            ref={field.ref}
            label={t('location.label')}
            required
            value={field.value ? { plz: field.value, city } : null}
            onChange={(chosen) => {
              setValue(`${prefix}.city`, chosen?.city ?? '', { shouldDirty: true });
              field.onChange(chosen?.plz ?? '');
            }}
            onBlur={field.onBlur}
            error={error(`${prefix}.plz`)}
            testId={prefix}
          />
        )}
      />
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
