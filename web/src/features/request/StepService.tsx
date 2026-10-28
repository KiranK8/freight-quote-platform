import {
  Checkbox,
  Fieldset,
  Group,
  NumberInput,
  SimpleGrid,
  Stack,
  Textarea,
  TextInput,
} from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import { Controller, useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useFormOptions } from '../../api/hooks';
import { datePickerA11y } from './datePickerA11y';
import type { FormValues } from './model';
import { asPath, useFieldError } from './formTools';

const EXTRA_FIELDS: Record<string, keyof FormValues['extras']> = {
  TAIL_LIFT_PICKUP: 'tail_lift_pickup',
  TAIL_LIFT_DELIVERY: 'tail_lift_delivery',
  AVIS: 'avis',
  PALLET_EXCHANGE: 'pallet_exchange',
};

export function StepService() {
  const { t, i18n } = useTranslation();
  const { control, register, watch } = useFormContext<FormValues>();
  const error = useFieldError();
  const options = useFormOptions();
  const en = i18n.language.startsWith('en');
  const levels = watch('serviceLevels');
  const adr = watch('adr');
  const pickupDate = watch('pickup.date');
  const fixed = levels.includes('FIXED_DAY') || levels.includes('FIXED_TIME');
  const check = (name: string, label: string) => (
    <Controller
      key={name}
      control={control}
      name={asPath(name)}
      render={({ field }) => (
        <Checkbox
          label={label}
          checked={!!field.value}
          onChange={(e) => field.onChange(e.currentTarget.checked)}
        />
      )}
    />
  );
  return (
    <Stack>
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
            <Group mt="xs">
              {(options.data?.service_levels ?? []).map((s) => (
                <Checkbox
                  key={s.code}
                  value={s.code}
                  label={en ? s.name_en : s.name_de}
                  disabled={s.code === 'STANDARD'}
                />
              ))}
            </Group>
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
      <Fieldset legend={t('request.service.extras')}>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          {(options.data?.extras ?? []).map((x) => {
            const key = EXTRA_FIELDS[x.code];
            // the website's own wording where the API's name alone is unclear (Avis)
            const label = t(`request.service.extraLabels.${x.code}`, {
              defaultValue: en ? x.name_en : x.name_de,
            });
            return key ? check(`extras.${key}`, label) : null;
          })}
          {check('dedicatedTruck', t('request.service.dedicatedTruck'))}
          {check('temperatureControlled', t('request.service.temperature'))}
          {check('adr', t('request.service.adr'))}
        </SimpleGrid>
        {adr && (
          <TextInput
            mt="sm"
            label={t('request.service.unNumbers')}
            placeholder="1203, 1993"
            required
            {...register('unNumbers')}
            error={error('unNumbers')}
            maw={360}
          />
        )}
      </Fieldset>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <Controller
          control={control}
          name="goodsValue"
          render={({ field }) => (
            <NumberInput
              label={t('request.service.goodsValue')}
              min={0}
              thousandSeparator={en ? ',' : '.'}
              decimalSeparator={en ? '.' : ','}
              value={field.value}
              onChange={(v) => field.onChange(v === '' ? '' : Number(v))}
              error={error('goodsValue')}
            />
          )}
        />
        <Group align="flex-end">{check('insurance', t('request.service.insurance'))}</Group>
      </SimpleGrid>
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
