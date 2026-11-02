import {
  Anchor,
  Checkbox,
  Group,
  List,
  Paper,
  ScrollArea,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { Controller, useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useFormOptions, useTerms } from '../../api/hooks';
import { formatDay } from '../../lib/dates';
import { formatNumber } from '../../lib/money';
import type { FormValues, StepKey } from './model';
import { useFieldError } from './formTools';

function Block({
  title,
  onEdit,
  children,
}: {
  title: string;
  onEdit: () => void;
  children: React.ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <Paper withBorder p="sm">
      <Group justify="space-between" mb={4}>
        <Text fw={600}>{title}</Text>
        <Anchor component="button" type="button" size="sm" onClick={onEdit}>
          {t('common.edit')}
        </Anchor>
      </Group>
      {children}
    </Paper>
  );
}

export function StepReview({ goTo }: { goTo: (step: StepKey) => void }) {
  const { t, i18n } = useTranslation();
  const { control, watch } = useFormContext<FormValues>();
  const error = useFieldError();
  const v = watch();
  const lang = i18n.language;
  const terms = useTerms(lang.startsWith('en') ? 'en' : 'de');
  const options = useFormOptions();
  const levelName = (code: string) => {
    const s = options.data?.service_levels.find((x) => x.code === code);
    return s ? (lang.startsWith('en') ? s.name_en : s.name_de) : code;
  };
  return (
    <Stack>
      <Title order={2} size="h3">
        {t('request.review.title')}
      </Title>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <Block title={t('request.steps.who')} onEdit={() => goTo('who')}>
          <Text size="sm">
            {v.isGuest
              ? `${v.guest.company} ${v.guest.name} ${v.guest.email}`
              : v.customerReference || '-'}
          </Text>
        </Block>
        <Block title={t('request.steps.route')} onEdit={() => goTo('route')}>
          <Text size="sm">
            {v.pickup.plz} {v.pickup.city} → {v.delivery.plz} {v.delivery.city}
          </Text>
          <Text size="sm">{t('quote.pickupOn', { date: formatDay(v.pickup.date, lang) })}</Text>
        </Block>
        <Block title={t('request.steps.goods')} onEdit={() => goTo('goods')}>
          <List size="sm">
            {v.lines.map((l, i) => (
              <List.Item key={i}>
                {l.quantity} × {l.packaging}
                {l.weight !== ''
                  ? `, ${formatNumber(l.weight, lang)} kg ${l.weightMode === 'TOTAL' ? t('request.goods.total') : t('request.goods.perUnit')}`
                  : ''}
                {l.description ? ` - ${l.description}` : ''}
              </List.Item>
            ))}
          </List>
        </Block>
        <Block title={t('request.steps.service')} onEdit={() => goTo('service')}>
          <Text size="sm">{v.serviceLevels.map(levelName).join(', ')}</Text>
        </Block>
      </SimpleGrid>
      <Paper withBorder p="sm">
        <Text fw={600} mb={4}>
          {t('request.review.terms')}
        </Text>
        <ScrollArea.Autosize
          mah={180}
          type="auto"
          // keyboard users can scroll the terms too (WCAG 2.1.1)
          viewportProps={{ tabIndex: 0, 'aria-label': t('request.review.terms') }}
        >
          <List size="sm" type="ordered" data-testid="terms">
            {(terms.data?.terms ?? []).map((term) => (
              <List.Item key={term.no}>{term.text}</List.Item>
            ))}
          </List>
        </ScrollArea.Autosize>
      </Paper>
      <Controller
        control={control}
        name="termsAccepted"
        render={({ field }) => (
          <Checkbox
            label={t('request.review.accept')}
            checked={field.value}
            onChange={(e) => field.onChange(e.currentTarget.checked)}
            error={error('termsAccepted')}
            required
            data-testid="terms-accept"
          />
        )}
      />
    </Stack>
  );
}
