import { Card, Divider, Group, Stack, Table, Text, Title } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useFormOptions } from '../../api/hooks';
import type { Line, QuoteStatus } from '../../api/types';
import { StatusBadge } from '../../components/StatusBadge';
import { formatDay } from '../../lib/dates';
import { formatMoney } from '../../lib/money';

export interface OptionView {
  quote_number?: string | null;
  version?: number | null;
  service_level: string;
  status: QuoteStatus;
  valid_until?: string | null;
  lines: Line[];
  net_eur?: string | null;
  vat_eur?: string | null;
  gross_eur?: string | null;
}

/** One price option. Amounts are shown exactly as the API sends them; while the price is
 *  being checked there are no lines and no amounts (decision 110). */
export function OptionCard({
  option,
  actions,
  stretch = true,
}: {
  option: OptionView;
  actions?: ReactNode;
  /** fill the grid cell (equal card heights side by side) */
  stretch?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const options = useFormOptions();
  const level = options.data?.service_levels.find((s) => s.code === option.service_level);
  const title = level
    ? lang.startsWith('en')
      ? level.name_en
      : level.name_de
    : option.service_level;
  const priced = option.gross_eur !== null && option.gross_eur !== undefined;
  return (
    <Card
      withBorder
      padding="md"
      data-testid={`option-${option.service_level}`}
      h={stretch ? '100%' : undefined}
    >
      <Stack gap="xs" h="100%">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Title order={3} size="h4">
            {title}
          </Title>
          <StatusBadge status={option.status} />
        </Group>
        {option.quote_number && (
          <Text size="xs" c="dimmed">
            {option.quote_number}
            {option.version ? ` · ${t('quote.version', { v: option.version })}` : ''}
            {option.valid_until
              ? ` · ${t('quote.validUntil', { date: formatDay(option.valid_until, lang) })}`
              : ''}
          </Text>
        )}
        {priced ? (
          <>
            <Table fz="sm" verticalSpacing={2} aria-label={t('quote.lines')}>
              <Table.Tbody>
                {option.lines.map((line, i) => (
                  <Table.Tr key={`${line.charge_code}-${i}`}>
                    <Table.Td>{line.description}</Table.Td>
                    <Table.Td className="amount">{formatMoney(line.amount, lang)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            <Divider />
            <Group justify="space-between">
              <Text size="sm">{t('quote.net')}</Text>
              <Text size="sm" className="amount">
                {formatMoney(option.net_eur, lang)}
              </Text>
            </Group>
            <Group justify="space-between">
              <Text size="sm">{t('quote.vat')}</Text>
              <Text size="sm" className="amount">
                {formatMoney(option.vat_eur, lang)}
              </Text>
            </Group>
            <Group justify="space-between">
              <Text fw={700}>{t('quote.gross')}</Text>
              <Text fw={700} className="amount" data-testid="gross">
                {formatMoney(option.gross_eur, lang)}
              </Text>
            </Group>
          </>
        ) : (
          option.status === 'PENDING_APPROVAL' && (
            <Text data-testid="pending">{t('quote.pending')}</Text>
          )
        )}
        {actions && <div style={{ marginTop: 'auto' }}>{actions}</div>}
      </Stack>
    </Card>
  );
}
