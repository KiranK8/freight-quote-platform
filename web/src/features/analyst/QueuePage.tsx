import { Anchor, Badge, Group, Select, Stack, Table, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useQueue } from '../../api/hooks';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { usePageTitle } from '../../components/usePageTitle';
import { formatMoney, formatNumber } from '../../lib/money';

/** Approval queue: oldest first, waiting time in working hours from the API; items over
 *  the target (config/api.yaml, 4 h) are highlighted - by colour AND text. */
export default function QueuePage() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  usePageTitle(t('analyst.queue'));
  const query = useQueue();
  const [reason, setReason] = useState<string | null>(null);
  const items = query.data?.items ?? [];
  const reasons = [...new Set(items.flatMap((i) => i.decision_reasons))].sort();
  const shown = reason ? items.filter((i) => i.decision_reasons.includes(reason)) : items;
  const target = Number(query.data?.review_target_hours ?? 4);
  return (
    <Stack>
      <Title order={1}>{t('analyst.queue')}</Title>
      {query.data && <Text>{t('analyst.queueCount', { count: query.data.total })}</Text>}
      <Select
        label={t('analyst.reason')}
        value={reason ?? ''}
        onChange={(v) => setReason(v || null)}
        data={[
          { value: '', label: t('myQuotes.all') },
          ...reasons.map((r) => ({ value: r, label: r })),
        ]}
        maw={320}
        allowDeselect={false}
        data-testid="reason-filter"
      />
      {query.isLoading && <Loading />}
      {query.error && <ErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && shown.length === 0 && <Text>{t('analyst.empty')}</Text>}
      {shown.length > 0 && (
        <Table.ScrollContainer minWidth={720}>
          <Table striped data-testid="queue">
            <Table.Thead>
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
                const late = hours > target;
                return (
                  <Table.Tr
                    key={item.quote_number}
                    bg={late ? 'var(--mantine-color-orange-0)' : undefined}
                  >
                    <Table.Td>
                      <Anchor component={Link} to={`/analyst/quotes/${item.quote_number}`}>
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
                          <Badge key={r} size="xs" variant="outline">
                            {r}
                          </Badge>
                        ))}
                      </Group>
                    </Table.Td>
                    <Table.Td>
                      {t('analyst.hours', { hours: formatNumber(hours, lang, 1) })}
                      {late && (
                        <Badge ml={4} size="xs" color="orange">
                          {t('analyst.overTarget', { hours: formatNumber(target, lang) })}
                        </Badge>
                      )}
                    </Table.Td>
                  </Table.Tr>
                );
              })}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  );
}
