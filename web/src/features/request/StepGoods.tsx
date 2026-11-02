import {
  ActionIcon,
  Alert,
  Box,
  Button,
  Checkbox,
  Group,
  NumberInput,
  Radio,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';
import { Info, Plus, Ruler, Trash2 } from 'lucide-react';
import { useEffect } from 'react';
import { Controller, useFieldArray, useFormContext, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useFormOptions, useTerms } from '../../api/hooks';
import type { PackagingOption } from '../../api/types';
import { PackagingIcon } from '../../graphics/PackagingIcon';
import { formatNumber } from '../../lib/money';
import { emptyLine, type FormValues } from './model';
import { asPath, useFieldError } from './formTools';
import { useRequestPreview } from './usePreview';

// the quote term about differing shipment data (ref.quote_terms no. 2): the hint repeats it
// word for word, so the form and the quote say the same
const DATA_TERM_NO = 2;

export function StepGoods() {
  const { t, i18n } = useTranslation();
  const { control, register, setValue, getValues } = useFormContext<FormValues>();
  const { fields, append, remove } = useFieldArray({ control, name: 'lines' });
  const lines = useWatch({ control, name: 'lines' });
  const error = useFieldError();
  const options = useFormOptions();
  const packaging = options.data?.packaging ?? [];
  const en = i18n.language.startsWith('en');
  const name = (p: PackagingOption) => (en ? p.name_en : p.name_de);

  const fillSizes = (i: number, chosen: PackagingOption, stackable: boolean) => {
    setValue(asPath(`lines.${i}.length`), chosen.length_cm ? Number(chosen.length_cm) : '');
    setValue(asPath(`lines.${i}.width`), chosen.width_cm ? Number(chosen.width_cm) : '');
    if (stackable) setValue(asPath(`lines.${i}.stackable`), chosen.default_stackable);
  };

  // a new line (the prefilled Euro pallet) gets the packaging's fixed length and width
  useEffect(() => {
    if (!packaging.length) return;
    getValues('lines').forEach((l, i) => {
      const chosen = packaging.find((x) => x.code === l.packaging);
      if (chosen?.length_cm && l.length === '' && l.width === '') fillSizes(i, chosen, false);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [packaging.length, fields.length]);

  const number = (path: string, label: string, required = false, placeholder?: string) => (
    <Controller
      control={control}
      name={asPath(path)}
      render={({ field }) => (
        <NumberInput
          label={label}
          required={required}
          min={0}
          decimalSeparator={en ? '.' : ','}
          allowNegative={false}
          placeholder={placeholder}
          value={field.value as number | ''}
          onChange={(v) => field.onChange(v === '' ? '' : Number(v))}
          onBlur={field.onBlur}
          error={error(path)}
          ref={field.ref}
        />
      )}
    />
  );
  return (
    <Stack gap="md">
      <ShipmentTypeInfo />
      <ExactSizesHint />
      {error('lines') && (
        <Alert color="red" role="alert">
          {error('lines')}
        </Alert>
      )}
      {fields.map((item, i) => {
        const p = `lines.${i}`;
        const pack = packaging.find((x) => x.code === lines?.[i]?.packaging);
        return (
          <Box
            key={item.id}
            component="fieldset"
            className="surface"
            p="md"
            m={0}
            style={{ boxShadow: 'none' }}
            aria-label={t('request.goods.line', { no: i + 1 })}
          >
            <Group justify="space-between" mb="sm">
              <Text fw={600} component="legend" style={{ float: 'left' }}>
                {t('request.goods.line', { no: i + 1 })}
              </Text>
              {fields.length > 1 && (
                <ActionIcon
                  variant="subtle"
                  color="red"
                  onClick={() => remove(i)}
                  aria-label={t('request.goods.remove', { no: i + 1 })}
                >
                  <Trash2 size={18} aria-hidden />
                </ActionIcon>
              )}
            </Group>
            <Controller
              control={control}
              name={asPath(`${p}.packaging`)}
              render={({ field }) => (
                <Radio.Group
                  label={t('request.goods.packaging')}
                  required
                  value={field.value as string}
                  onChange={(code) => {
                    field.onChange(code);
                    const chosen = packaging.find((x) => x.code === code);
                    if (chosen) fillSizes(i, chosen, true);
                  }}
                  error={error(`${p}.packaging`)}
                  data-testid={`packaging-${i}`}
                >
                  <SimpleGrid cols={{ base: 2, xs: 3, md: 4 }} spacing="xs" mt={6}>
                    {packaging.map((x) => (
                      <Radio.Card
                        key={x.code}
                        value={x.code}
                        className="choice-card"
                        data-checked={field.value === x.code}
                        data-testid={`pack-${i}-${x.code}`}
                        style={{ flexDirection: 'column', alignItems: 'center', gap: 4 }}
                      >
                        <PackagingIcon code={x.code} size={48} />
                        <Text size="sm" fw={600} ta="center" lh={1.2}>
                          {name(x)}
                        </Text>
                        <Text size="xs" c="dimmed" ta="center">
                          {x.length_cm && x.width_cm
                            ? `${formatNumber(x.length_cm, i18n.language)} × ${formatNumber(x.width_cm, i18n.language)} cm`
                            : t('request.goods.ownSizes')}
                        </Text>
                      </Radio.Card>
                    ))}
                  </SimpleGrid>
                </Radio.Group>
              )}
            />
            <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} mt="md">
              {number(`${p}.quantity`, t('request.goods.quantity'), true)}
              {number(`${p}.length`, t('request.goods.length'), !!pack?.dimensions_required)}
              {number(`${p}.width`, t('request.goods.width'), !!pack?.dimensions_required)}
              {number(
                `${p}.height`,
                t('request.goods.height'),
                true,
                pack?.max_height_cm
                  ? `max. ${formatNumber(pack.max_height_cm, i18n.language)}`
                  : undefined,
              )}
              <Controller
                control={control}
                name={asPath(`${p}.weightMode`)}
                render={({ field }) => (
                  <Stack gap={4}>
                    <Text size="sm" fw={500} id={`${p}-mode`}>
                      {t('request.goods.weightMode')}
                    </Text>
                    <SegmentedControl
                      aria-labelledby={`${p}-mode`}
                      value={field.value as string}
                      onChange={field.onChange}
                      data={[
                        { value: 'TOTAL', label: t('request.goods.total') },
                        { value: 'PER_UNIT', label: t('request.goods.perUnit') },
                      ]}
                    />
                  </Stack>
                )}
              />
              {number(`${p}.weight`, t('request.goods.weight'), true)}
              <Controller
                control={control}
                name={asPath(`${p}.stackable`)}
                render={({ field }) => (
                  <Checkbox
                    mt={{ base: 0, xs: 'xl' }}
                    label={t('request.goods.stackable')}
                    checked={field.value as boolean}
                    onChange={(e) => field.onChange(e.currentTarget.checked)}
                  />
                )}
              />
            </SimpleGrid>
            <TextInput
              mt="sm"
              label={t('request.goods.description')}
              {...register(asPath(`${p}.description`))}
            />
          </Box>
        );
      })}
      <Button
        variant="light"
        onClick={() => append(emptyLine())}
        w="fit-content"
        leftSection={<Plus size={16} aria-hidden />}
      >
        {t('request.goods.add')}
      </Button>
    </Stack>
  );
}

/** How the shipment type is chosen (limits from the rules via the API) and what the goods
 *  entered so far come to. Only the dedicated truck is the customer's choice. */
function ShipmentTypeInfo() {
  const { t, i18n } = useTranslation();
  const options = useFormOptions();
  const preview = useRequestPreview();
  const limit = (type: string) => options.data?.service_types.find((s) => s.service_type === type);
  const groupage = limit('GROUPAGE');
  const partLoad = limit('PART_LOAD');
  if (!groupage || !partLoad) return null;
  const n = (v: string | number, digits = 0) => formatNumber(v, i18n.language, digits);
  const type = preview && preview.lines.length > 0 ? preview.service_type : undefined;
  return (
    <Box className="info-box" data-testid="type-info">
      <Group gap="xs" wrap="nowrap" align="flex-start">
        <Info
          size={18}
          color="var(--fq-teal-text)"
          aria-hidden
          style={{ flex: 'none', marginTop: 2 }}
        />
        <Stack gap={4}>
          <Text size="sm">
            {t('request.types.info', {
              groupageKg: n(groupage.max_chargeable_kg),
              groupageLdm: n(groupage.max_ldm, 1),
              partLoadKg: n(partLoad.max_chargeable_kg),
            })}
          </Text>
          <Text size="sm" c="dimmed">
            {t('request.types.choice')}
          </Text>
          {type !== undefined && (
            <Text size="sm" fw={600} aria-live="polite" data-testid="type-result">
              {type
                ? t('request.types.result', { type: t(`request.types.${type}`) })
                : t('graphics.overTruck')}
            </Text>
          )}
        </Stack>
      </Group>
    </Box>
  );
}

function ExactSizesHint() {
  const { t, i18n } = useTranslation();
  const terms = useTerms(i18n.language.startsWith('en') ? 'en' : 'de');
  const term = terms.data?.terms.find((x) => x.no === DATA_TERM_NO)?.text;
  return (
    <Box className="hint-box" data-testid="exact-sizes">
      <Group gap="xs" wrap="nowrap" align="flex-start">
        <Ruler
          size={18}
          color="var(--fq-warning-text)"
          aria-hidden
          style={{ flex: 'none', marginTop: 2 }}
        />
        <Stack gap={2}>
          <Text size="sm" fw={600}>
            {t('request.goods.exactTitle')}
          </Text>
          {term && <Text size="sm">{term}</Text>}
        </Stack>
      </Group>
    </Box>
  );
}
