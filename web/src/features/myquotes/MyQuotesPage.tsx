import {
  Anchor,
  Box,
  Button,
  Group,
  Pagination,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { ArrowRight, Plus, Search } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useFormOptions, useMyQuotes } from '../../api/hooks';
import type { QuoteStatus, QuoteSummary } from '../../api/types';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { StatusBadge } from '../../components/StatusBadge';
import { usePageTitle } from '../../components/usePageTitle';
import { EmptyQuotesIllustration } from '../../graphics/Illustrations';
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
  const options = useFormOptions();
  const narrow = useMediaQuery('(max-width: 48em)');
  const items = (query.data?.items ?? []).filter(
    (q) => !search || (q.customer_reference ?? '').toLowerCase().includes(search.toLowerCase()),
  );
  const pages = Math.max(1, Math.ceil((query.data?.total ?? 0) / PAGE));
  const level = (code: string) => {
    const s = options.data?.service_levels.find((x) => x.code === code);
    return s ? (lang.startsWith('en') ? s.name_en : s.name_de) : code;
  };
  const link = (q: QuoteSummary) => (
    <Anchor component={Link} to={`/quotes/${q.quote_number}`} fw={600}>
      {q.quote_number}
    </Anchor>
  );
  return (
    <Stack gap="lg">
      <Group justify="space-between" wrap="wrap">
        <Title order={1}>{t('myQuotes.title')}</Title>
        <Button component={Link} to="/request" leftSection={<Plus size={16} aria-hidden />}>
          {t('nav.request')}
        </Button>
      </Group>
      <Group align="flex-end" wrap="wrap" className="surface" p="md">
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
          leftSection={<Search size={16} aria-hidden />}
          value={search}
          onChange={(e) => setSearch(e.currentTarget.value)}
          data-testid="reference-search"
        />
      </Group>
      {query.isLoading && <Loading />}
      {query.error && <ErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && items.length === 0 && (
        <Stack align="center" gap="sm" py="xl" className="surface" data-testid="empty">
          <EmptyQuotesIllustration />
          <Text fw={600}>{status || search ? t('myQuotes.emptyFilter') : t('myQuotes.empty')}</Text>
          {!status && !search && (
            <Button component={Link} to="/request" variant="light">
              {t('home.start')}
            </Button>
          )}
        </Stack>
      )}
      {items.length > 0 &&
        (narrow ? (
          <SimpleGrid cols={1} spacing="sm" data-testid="quote-list">
            {items.map((q) => (
              <Box key={q.quote_number} className="surface" p="md">
                <Group justify="space-between" wrap="nowrap" mb={4}>
                  {link(q)}
                  <StatusBadge status={q.status} />
                </Group>
                <Group gap={4} wrap="nowrap">
                  <Text size="sm">{q.pickup_plz}</Text>
                  <ArrowRight size={14} aria-label={t('request.summary.to')} />
                  <Text size="sm">{q.delivery_plz}</Text>
                  <Text size="sm" c="dimmed">
                    · {level(q.service_level)}
                  </Text>
                </Group>
                {q.customer_reference && (
                  <Text size="sm" c="dimmed">
                    {q.customer_reference}
                  </Text>
                )}
                <Group justify="space-between" mt={6}>
                  <Text size="xs" c="dimmed">
                    {t('myQuotes.validUntil')} {formatDay(q.valid_until, lang)}
                  </Text>
                  <Text fw={700} className="amount">
                    {formatMoney(q.gross_eur, lang)}
                  </Text>
                </Group>
              </Box>
            ))}
          </SimpleGrid>
        ) : (
          <Box className="surface" style={{ overflow: 'hidden' }}>
            <Table
              highlightOnHover
              verticalSpacing="sm"
              horizontalSpacing="md"
              data-testid="quote-list"
            >
              <Table.Thead bg="var(--fq-bg)">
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
                    <Table.Td>{level(q.service_level)}</Table.Td>
                    <Table.Td>
                      {q.pickup_plz} → {q.delivery_plz}
                    </Table.Td>
                    <Table.Td>{q.customer_reference ?? ''}</Table.Td>
                    <Table.Td className="amount" fw={600}>
                      {formatMoney(q.gross_eur, lang)}
                    </Table.Td>
                    <Table.Td>{formatDay(q.valid_until, lang)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Box>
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
