import {
  Anchor,
  Badge,
  Box,
  Chip,
  Group,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { CheckCircle2, Hourglass, Inbox, Percent } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useAnalystSummary, useQueue } from '../../api/hooks';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { usePageTitle } from '../../components/usePageTitle';
import { EmptyQueueIllustration } from '../../graphics/Illustrations';
import { formatMoney, formatNumber } from '../../lib/money';

/** Waiting time against the review target (config/api.yaml): fine below half of it, soon
 *  due below the target, late above - by colour AND text. */
function ageLevel(hours: number, target: number): 'ok' | 'soon' | 'late' {
  if (hours > target) return 'late';
  return hours > target / 2 ? 'soon' : 'ok';
}
const AGE_COLOR = { ok: 'green', soon: 'orange', late: 'red' } as const;

function Kpi({
  icon,
  label,
  value,
  testId,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  testId: string;
}) {
  return (
    <Box className="surface" p="md" data-testid={testId}>
      <Group gap="sm" wrap="nowrap">
        <span className="icon-tile">{icon}</span>
        <Stack gap={0}>
          <Text size="xs" c="dimmed" fw={500}>
            {label}
          </Text>
          <Text size="xl" fw={700} className="amount" ta="left">
            {value}
          </Text>
        </Stack>
      </Group>
    </Box>
  );
}

/** Approval queue: KPI tiles from GET /analyst/summary, oldest first, waiting time in
 *  working hours from the API. */
export default function QueuePage() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  usePageTitle(t('analyst.queue'));
  const query = useQueue();
  const summary = useAnalystSummary();
  const [reasons, setReasons] = useState<string[]>([]);
  const items = query.data?.items ?? [];
  const allReasons = [...new Set(items.flatMap((i) => i.decision_reasons))].sort();
  const shown = reasons.length
    ? items.filter((i) => reasons.some((r) => i.decision_reasons.includes(r)))
    : items;
  const target = Number(query.data?.review_target_hours ?? summary.data?.review_target_hours ?? 0);
  const s = summary.data;
  const dash = '–';
  return (
    <Stack gap="lg">
      <Title order={1}>{t('analyst.queue')}</Title>
      <SimpleGrid cols={{ base: 2, md: 4 }} spacing="md" data-testid="kpis">
        <Kpi
          icon={<Inbox size={22} aria-hidden />}
          label={t('analyst.kpi.waiting')}
          value={s ? formatNumber(s.waiting, lang) : dash}
          testId="kpi-waiting"
        />
        <Kpi
          icon={<Hourglass size={22} aria-hidden />}
          label={t('analyst.kpi.oldest')}
          value={
            s?.oldest_waiting_working_hours != null
              ? t('analyst.hours', { hours: formatNumber(s.oldest_waiting_working_hours, lang, 1) })
              : dash
          }
          testId="kpi-oldest"
        />
        <Kpi
          icon={<CheckCircle2 size={22} aria-hidden />}
          label={t('analyst.kpi.approvedToday')}
          value={s ? formatNumber(s.approved_today, lang) : dash}
          testId="kpi-approved"
        />
        <Kpi
          icon={<Percent size={22} aria-hidden />}
          label={t('analyst.kpi.margin')}
          value={
            s?.average_margin_pct_waiting != null
              ? `${formatNumber(s.average_margin_pct_waiting, lang, 1)} %`
              : dash
          }
          testId="kpi-margin"
        />
      </SimpleGrid>
      {query.data && (
        <Text c="dimmed">
          {t('analyst.queueCount', { count: query.data.total })} ·{' '}
          {t('analyst.target', { hours: formatNumber(target, lang) })}
        </Text>
      )}
      {allReasons.length > 0 && (
        <Group gap="xs" role="group" aria-label={t('analyst.reasons')} data-testid="reason-filter">
          <Chip.Group multiple value={reasons} onChange={setReasons}>
            {allReasons.map((r) => (
              <Chip key={r} value={r} size="sm" variant="light">
                {r}
              </Chip>
            ))}
          </Chip.Group>
        </Group>
      )}
      {query.isLoading && <Loading />}
      {query.error && <ErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && shown.length === 0 && (
        <Stack align="center" gap="sm" py="xl" className="surface" data-testid="queue-empty">
          <EmptyQueueIllustration />
          <Text fw={600}>{t('analyst.empty')}</Text>
        </Stack>
      )}
      {shown.length > 0 && (
        <Box className="surface" style={{ overflow: 'hidden' }}>
          <Table.ScrollContainer minWidth={760}>
            <Table highlightOnHover verticalSpacing="sm" data-testid="queue">
              <Table.Thead bg="var(--fq-bg)">
                <Table.Tr>
                  <Table.Th>{t('myQuotes.number')}</Table.Th>
                  <Table.Th>{t('analyst.customer')}</Table.Th>
                  <Table.Th>{t('myQuotes.level')}</Table.Th>
                  <Table.Th className="amount">{t('quote.gross')}</Table.Th>
                  <Table.Th className="amount">{t('analyst.margin')}</Table.Th>
                  <Table.Th>{t('analyst.reasons')}</Table.Th>
                  <Table.Th>{t('analyst.age')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {shown.map((item) => {
                  const hours = Number(item.waiting_working_hours ?? 0);
                  const age = ageLevel(hours, target);
                  return (
                    <Table.Tr key={item.quote_number} data-age={age}>
                      <Table.Td>
                        <Anchor
                          component={Link}
                          to={`/analyst/quotes/${item.quote_number}`}
                          fw={600}
                        >
                          {item.quote_number}
                        </Anchor>
                      </Table.Td>
                      <Table.Td>{item.customer_id ?? '-'}</Table.Td>
                      <Table.Td>{item.service_level}</Table.Td>
                      <Table.Td className="amount">{formatMoney(item.gross_eur, lang)}</Table.Td>
                      <Table.Td className="amount">
                        {item.margin_pct === null
                          ? ''
                          : `${formatNumber(item.margin_pct, lang, 1)} %`}
                      </Table.Td>
                      <Table.Td>
                        <Group gap={4}>
                          {item.decision_reasons.map((r) => (
                            <Badge key={r} size="sm" variant="light" color="navy" radius="sm">
                              {r}
                            </Badge>
                          ))}
                        </Group>
                      </Table.Td>
                      <Table.Td>
                        <Badge
                          variant="light"
                          color={AGE_COLOR[age]}
                          radius="sm"
                          size="md"
                          data-testid={`age-${item.quote_number}`}
                          styles={{ label: { textTransform: 'none' } }}
                        >
                          {t('analyst.hours', { hours: formatNumber(hours, lang, 1) })}
                          {age === 'late'
                            ? ` · ${t('analyst.overTarget', { hours: formatNumber(target, lang) })}`
                            : ''}
                        </Badge>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Box>
      )}
    </Stack>
  );
}
