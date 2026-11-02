import {
  Badge,
  Box,
  Collapse,
  Divider,
  Group,
  Stack,
  Table,
  Text,
  UnstyledButton,
} from '@mantine/core';
import { CalendarCheck, ChevronDown, Clock, Truck, Zap } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useFormOptions } from '../../api/hooks';
import type { Line, QuoteStatus } from '../../api/types';
import { StatusBadge } from '../../components/StatusBadge';
import { formatDay } from '../../lib/dates';
import { formatMoney } from '../../lib/money';
import type { OptionBadge } from './status';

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

const LEVEL_ICONS: Record<string, ReactNode> = {
  STANDARD: <Truck size={20} aria-hidden />,
  EXPRESS: <Zap size={20} aria-hidden />,
  FIXED_DAY: <CalendarCheck size={20} aria-hidden />,
  FIXED_TIME: <Clock size={20} aria-hidden />,
};

/** One price option. Amounts are shown exactly as the API sends them; while the price is
 *  being checked there are no lines and no amounts (decision 110). */
export function OptionCard({
  option,
  actions,
  badges = [],
  stretch = true,
}: {
  option: OptionView;
  actions?: ReactNode;
  badges?: OptionBadge[];
  /** fill the grid cell (equal card heights side by side) */
  stretch?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const options = useFormOptions();
  const [open, setOpen] = useState(false);
  const level = options.data?.service_levels.find((s) => s.code === option.service_level);
  const title = level
    ? lang.startsWith('en')
      ? level.name_en
      : level.name_de
    : option.service_level;
  const priced = option.gross_eur !== null && option.gross_eur !== undefined;
  const linesId = `lines-${option.service_level}`;
  return (
    <Box
      className="surface"
      p="md"
      data-testid={`option-${option.service_level}`}
      h={stretch ? '100%' : undefined}
      style={badges.includes('CHEAPEST') ? { borderColor: 'var(--fq-amber)' } : undefined}
    >
      <Stack gap="sm" h="100%">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Group gap="xs" wrap="nowrap">
            <span className="icon-tile" style={{ width: 36, height: 36 }}>
              {LEVEL_ICONS[option.service_level] ?? <Truck size={20} aria-hidden />}
            </span>
            <Text component="h3" fw={600} size="lg" m={0}>
              {title}
            </Text>
          </Group>
          <StatusBadge status={option.status} />
        </Group>
        {badges.length > 0 && (
          <Group gap={6}>
            {badges.includes('CHEAPEST') && (
              <Badge color="amber.5" data-testid="badge-cheapest">
                {t('quote.cheapest')}
              </Badge>
            )}
            {badges.includes('FASTEST') && (
              <Badge color="teal" variant="light" data-testid="badge-fastest">
                {t('quote.fastest')}
              </Badge>
            )}
          </Group>
        )}
        {priced ? (
          <>
            <Box>
              <Text className="total" data-testid="gross">
                {formatMoney(option.gross_eur, lang)}
              </Text>
              <Text size="sm" c="dimmed" data-testid="net-vat">
                {t('quote.netPlusVat', {
                  net: formatMoney(option.net_eur, lang),
                  vat: formatMoney(option.vat_eur, lang),
                })}
              </Text>
            </Box>
            <UnstyledButton
              onClick={() => setOpen((o) => !o)}
              aria-expanded={open}
              aria-controls={linesId}
              data-testid={`lines-toggle-${option.service_level}`}
              className="no-print"
              style={{ color: 'var(--fq-primary)', fontWeight: 500, fontSize: 14 }}
            >
              <Group gap={4}>
                {open ? t('quote.hideLines') : t('quote.showLines', { count: option.lines.length })}
                <ChevronDown
                  size={16}
                  aria-hidden
                  style={{
                    transform: open ? 'rotate(180deg)' : undefined,
                    transition: 'transform var(--fq-fast) var(--fq-ease)',
                  }}
                />
              </Group>
            </UnstyledButton>
            <Collapse expanded={open} id={linesId} className="print-open">
              <Table fz="sm" verticalSpacing={4} aria-label={t('quote.lines')}>
                <Table.Tbody>
                  {option.lines.map((line, i) => (
                    <Table.Tr key={`${line.charge_code}-${i}`}>
                      <Table.Td>{line.description}</Table.Td>
                      <Table.Td className="amount">{formatMoney(line.amount, lang)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
              <Divider my={4} />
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
                <Text size="sm" fw={700}>
                  {t('quote.gross')}
                </Text>
                <Text size="sm" fw={700} className="amount">
                  {formatMoney(option.gross_eur, lang)}
                </Text>
              </Group>
            </Collapse>
          </>
        ) : (
          option.status === 'PENDING_APPROVAL' && (
            <Text data-testid="pending">{t('quote.pending')}</Text>
          )
        )}
        {option.quote_number && (
          <Text size="xs" c="dimmed">
            {option.quote_number}
            {option.version ? ` · ${t('quote.version', { v: option.version })}` : ''}
            {option.valid_until
              ? ` · ${t('quote.validUntil', { date: formatDay(option.valid_until, lang) })}`
              : ''}
          </Text>
        )}
        {actions && <div style={{ marginTop: 'auto' }}>{actions}</div>}
      </Stack>
    </Box>
  );
}
