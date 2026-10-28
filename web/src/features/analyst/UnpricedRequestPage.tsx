import { Alert, Badge, Card, Code, List, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { ApiError } from '../../api/client';
import { useAnalystRequest } from '../../api/hooks';
import { BackLink } from '../../components/BackLink';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { NotFoundPage } from '../../components/SimplePages';
import { usePageTitle } from '../../components/usePageTitle';
import { formatDay } from '../../lib/dates';
import { AnalystOptionCard } from './AnalystQuotePage';

/** A request as priced at submission - also one that could not be priced at all
 *  (NEEDS_APPROVAL: price on request, over truck capacity, address abroad). */
export default function UnpricedRequestPage() {
  const { requestId = '' } = useParams();
  const { t, i18n } = useTranslation();
  usePageTitle(t('analyst.unpriced'));
  const query = useAnalystRequest(requestId);
  if (query.isLoading) return <Loading />;
  if (query.error instanceof ApiError && query.error.status === 404) return <NotFoundPage />;
  if (query.error || !query.data) return <ErrorAlert error={query.error} />;
  const v = query.data;
  return (
    <Stack>
      <BackLink to="/analyst" label={t('back.queue')} />
      <Title order={1} size="h2">
        {v.options.length ? v.request_id : t('analyst.unpriced')}
      </Title>
      <Text c="dimmed">
        {v.request_id} · {t('analyst.customer')} {v.customer_id ?? '-'} ·{' '}
        {formatDay(v.price_date, i18n.language)}
      </Text>
      {!v.options.length && <Alert color="orange">{t('analyst.unpricedLead')}</Alert>}
      {v.unpriced_reasons.length > 0 && (
        <List data-testid="unpriced-reasons">
          {v.unpriced_reasons.map((r) => (
            <List.Item key={r.code}>
              <Badge size="xs" mr={4}>
                {r.code}
              </Badge>
              {r.message_en}
            </List.Item>
          ))}
        </List>
      )}
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        {v.options.map((o) => (
          <AnalystOptionCard key={o.service_level} option={o} />
        ))}
      </SimpleGrid>
      <Card withBorder>
        <Text fw={600}>{t('analyst.trace')}</Text>
        <Code block>{v.trace_summary.join('\n')}</Code>
      </Card>
    </Stack>
  );
}
