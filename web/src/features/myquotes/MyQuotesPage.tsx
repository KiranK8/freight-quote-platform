import {
  Anchor,
  Card,
  Group,
  Pagination,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useMyQuotes } from '../../api/hooks';
import type { QuoteStatus, QuoteSummary } from '../../api/types';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { StatusBadge } from '../../components/StatusBadge';
import { usePageTitle } from '../../components/usePageTitle';
import { formatDay } from '../../lib/dates';
import { formatMoney } from '../../lib/money';

const PAGE = 20;
const STATUSES: QuoteStatus[] = [
  'SHOWN',
  'PENDING_APPROVAL',
  'APPROVED',
  'ACCEPTED',
  'DECLINED',
  'EXPIRED',
  'WITHDRAWN',
];

export function MyQuotesPage() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  usePageTitle(t('myQuotes.title'));
  const [status, setStatus] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const query = useMyQuotes(status, PAGE, (page - 1) * PAGE);
  const narrow = useMediaQuery('(max-width: 48em)');
  const items = (query.data?.items ?? []).filter(
    (q) => !search || (q.customer_reference ?? '').toLowerCase().includes(search.toLowerCase()),
  );
  const pages = Math.max(1, Math.ceil((query.data?.total ?? 0) / PAGE));
  const link = (q: QuoteSummary) => (
    <Anchor component={Link} to={`/quotes/${q.quote_number}`}>
      {q.quote_number}
    </Anchor>
  );
  return (
    <Stack>
      <Title order={1}>{t('myQuotes.title')}</Title>
      <Group align="flex-end" wrap="wrap">
        <Select
          label={t('myQuotes.status')}
          value={status ?? ''}
          onChange={(v) => {
            setStatus(v || null);
            setPage(1);
          }}
          data={[
            { value: '', label: t('myQuotes.all') },
            ...STATUSES.map((s) => ({ value: s, label: t(`status.${s}`) })),
          ]}
          allowDeselect={false}
          data-testid="status-filter"
        />
        <TextInput
          label={t('myQuotes.search')}
          description={t('myQuotes.searchHint')}
          value={search}
          onChange={(e) => setSearch(e.currentTarget.value)}
          data-testid="reference-search"
        />
      </Group>
      {query.isLoading && <Loading />}
      {query.error && <ErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && items.length === 0 && (
        <Text data-testid="empty">
          {status || search ? t('myQuotes.emptyFilter') : t('myQuotes.empty')}
        </Text>
      )}
      {items.length > 0 &&
        (narrow ? (
          <Stack data-testid="quote-list">
            {items.map((q) => (
              <Card key={q.quote_number} withBorder>
                <Group justify="space-between">
                  {link(q)}
                  <StatusBadge status={q.status} />
                </Group>
                <Text size="sm">
                  {q.pickup_plz} → {q.delivery_plz} · {q.customer_reference ?? ''}
                </Text>
                <Text size="sm" fw={600}>
                  {formatMoney(q.gross_eur, lang)}
                </Text>
              </Card>
            ))}
          </Stack>
        ) : (
          <Table striped highlightOnHover data-testid="quote-list">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('myQuotes.number')}</Table.Th>
                <Table.Th>{t('myQuotes.status')}</Table.Th>
                <Table.Th>{t('myQuotes.level')}</Table.Th>
                <Table.Th>{t('myQuotes.route')}</Table.Th>
                <Table.Th>{t('myQuotes.reference')}</Table.Th>
                <Table.Th className="amount">{t('myQuotes.gross')}</Table.Th>
                <Table.Th>{t('myQuotes.validUntil')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {items.map((q) => (
                <Table.Tr key={q.quote_number}>
                  <Table.Td>{link(q)}</Table.Td>
                  <Table.Td>
                    <StatusBadge status={q.status} />
                  </Table.Td>
                  <Table.Td>{q.service_level}</Table.Td>
                  <Table.Td>
                    {q.pickup_plz} → {q.delivery_plz}
                  </Table.Td>
                  <Table.Td>{q.customer_reference ?? ''}</Table.Td>
                  <Table.Td className="amount">{formatMoney(q.gross_eur, lang)}</Table.Td>
                  <Table.Td>{formatDay(q.valid_until, lang)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        ))}
      {pages > 1 && (
        <Pagination
          total={pages}
          value={page}
          onChange={setPage}
          aria-label={t('myQuotes.pages')}
          getItemProps={(n) => ({ 'aria-label': t('myQuotes.page', { page: n }) })}
          getControlProps={(control) => ({ 'aria-label': t(`myQuotes.${control}Page`) })}
        />
      )}
    </Stack>
  );
}
