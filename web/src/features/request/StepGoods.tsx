import {
  ActionIcon,
  Alert,
  Button,
  Card,
  Checkbox,
  Group,
  NumberInput,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';
import { Controller, useFieldArray, useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useFormOptions } from '../../api/hooks';
import { formatNumber } from '../../lib/money';
import { emptyLine, type FormValues } from './model';
import { asPath, useFieldError } from './formTools';

export function StepGoods() {
  const { t, i18n } = useTranslation();
  const { control, register, setValue, getValues } = useFormContext<FormValues>();
  const { fields, append, remove } = useFieldArray({ control, name: 'lines' });
  const error = useFieldError();
  const options = useFormOptions();
  const packaging = options.data?.packaging ?? [];
  const name = (code: string) => {
    const p = packaging.find((x) => x.code === code);
    return p ? (i18n.language.startsWith('en') ? p.name_en : p.name_de) : code;
  };
  const number = (path: string, label: string, required = false, placeholder?: string) => (
    <Controller
      control={control}
      name={asPath(path)}
      render={({ field }) => (
        <NumberInput
          label={label}
          required={required}
          min={0}
          decimalSeparator={i18n.language.startsWith('en') ? '.' : ','}
          allowNegative={false}
          placeholder={placeholder}
          value={field.value as number | ''}
          onChange={(v) => field.onChange(v === '' ? '' : Number(v))}
          onBlur={field.onBlur}
          error={error(path)}
        />
      )}
    />
  );
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        {t('request.goods.defaultsHint')}
      </Text>
      {error('lines') && (
        <Alert color="red" role="alert">
          {error('lines')}
        </Alert>
      )}
      {fields.map((item, i) => {
        const p = `lines.${i}`;
        const pack = packaging.find((x) => x.code === getValues(asPath(`${p}.packaging`)));
        return (
          <Card
            key={item.id}
            withBorder
            component="fieldset"
            aria-label={t('request.goods.line', { no: i + 1 })}
          >
            <Group justify="space-between" mb="xs">
              <Text fw={600} component="legend">
                {t('request.goods.line', { no: i + 1 })}
              </Text>
              {fields.length > 1 && (
                <ActionIcon
                  variant="subtle"
                  color="red"
                  onClick={() => remove(i)}
                  aria-label={t('request.goods.remove', { no: i + 1 })}
                >
                  ×
                </ActionIcon>
              )}
            </Group>
            <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
              {number(`${p}.quantity`, t('request.goods.quantity'), true)}
              <Controller
                control={control}
                name={asPath(`${p}.packaging`)}
                render={({ field }) => (
                  <Select
                    label={t('request.goods.packaging')}
                    required
                    data={packaging.map((x) => ({ value: x.code, label: name(x.code) }))}
                    value={field.value as string}
                    allowDeselect={false}
                    onChange={(code) => {
                      field.onChange(code ?? '');
                      const chosen = packaging.find((x) => x.code === code);
                      if (chosen) {
                        // fixed sizes of the packaging and its stackable default
                        setValue(
                          asPath(`${p}.length`),
                          chosen.length_cm ? Number(chosen.length_cm) : '',
                        );
                        setValue(
                          asPath(`${p}.width`),
                          chosen.width_cm ? Number(chosen.width_cm) : '',
                        );
                        setValue(asPath(`${p}.stackable`), chosen.default_stackable);
                      }
                    }}
                    error={error(`${p}.packaging`)}
                  />
                )}
              />
              {number(
                `${p}.length`,
                t('request.goods.length'),
                !!pack?.dimensions_required,
                pack?.length_cm ?? undefined,
              )}
              {number(
                `${p}.width`,
                t('request.goods.width'),
                !!pack?.dimensions_required,
                pack?.width_cm ?? undefined,
              )}
              {number(
                `${p}.height`,
                t('request.goods.height'),
                !!pack?.dimensions_required,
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
                    mt="xl"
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
          </Card>
        );
      })}
      <Button variant="light" onClick={() => append(emptyLine())} w="fit-content">
        + {t('request.goods.add')}
      </Button>
    </Stack>
  );
}
