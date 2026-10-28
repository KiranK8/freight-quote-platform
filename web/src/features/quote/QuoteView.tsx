import {
  Alert,
  Button,
  Group,
  List,
  Paper,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { useQueries } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { apiGet } from '../../api/client';
import type { QuoteDetail } from '../../api/types';
import { BackLink } from '../../components/BackLink';
import { StatusBadge } from '../../components/StatusBadge';
import { apiText } from '../../i18n';
import { formatDay } from '../../lib/dates';
import { formatNumber } from '../../lib/money';
import { OptionCard } from './OptionCard';
import { QuoteActions } from './QuoteActions';

const CHANGEABLE = ['SHOWN', 'PENDING_APPROVAL', 'APPROVED'];

export interface BackLink {
  to: string;
  label: string;
  state?: unknown;
}

/** The quote page of customers and guests (one component, decision 112). Customers and
 *  guests (one link per request, decision 123) see all options of the request side by
 *  side. `back` is a real link to where the user came from (decision 124). */
export function QuoteView({
  quote,
  token,
  requestToken,
  allOptions,
  back,
}: {
  quote: QuoteDetail;
  token?: string;
  requestToken?: string;
  allOptions?: QuoteDetail[];
  back?: BackLink;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const customer = !token && !requestToken;
  const others = useQueries({
    queries:
      customer && !allOptions
        ? quote.other_options.map((o) => ({
            queryKey: ['quote', o.quote_number],
            queryFn: () => apiGet<QuoteDetail>(`/v1/quotes/${o.quote_number}`),
          }))
        : [],
  });
  const options = allOptions ?? [
    quote,
    ...others.map((o) => o.data).filter((d): d is QuoteDetail => !!d),
  ];

  // Announce a status change (e.g. pending -> approved) to screen readers (aria-live).
  const previous = useRef(quote.status);
  const [announcement, setAnnouncement] = useState('');
  useEffect(() => {
    if (previous.current !== quote.status) {
      setAnnouncement(t('quote.statusChanged', { status: t(`status.${quote.status}`) }));
      previous.current = quote.status;
    }
  }, [quote.status, t]);

  return (
    <Stack gap="md">
      {back && <BackLink to={back.to} label={back.label} state={back.state} />}
      <div aria-live="polite" className="visually-hidden" data-testid="announcement">
        {announcement}
      </div>
      <Group justify="space-between" align="flex-start" wrap="wrap">
        <Stack gap={2}>
          <Title order={1} size="h2">
            {t('quote.title', { no: quote.quote_number })}
          </Title>
          <Text c="dimmed">
            {t('quote.version', { v: quote.version })} ·{' '}
            {t('quote.validUntil', { date: formatDay(quote.valid_until, lang) })}
          </Text>
        </Stack>
        <StatusBadge status={quote.status} />
      </Group>

      {quote.messages.map((m) => (
        <Alert
          key={m.code}
          role="status"
          color={m.code === 'MESSAGE_FROM_PRICING' ? 'orange' : 'blue'}
          data-testid={`message-${m.code}`}
        >
          {apiText(m, lang)}
        </Alert>
      ))}
      {quote.status === 'PENDING_APPROVAL' && (
        <Text size="sm" c="dimmed">
          {t('quote.pendingRefresh')}
        </Text>
      )}

      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Paper withBorder p="sm">
          <Title order={2} size="h5" mb={4}>
            {t('quote.route')}
          </Title>
          <Text>
            {quote.pickup_plz} {quote.pickup_city} → {quote.delivery_plz} {quote.delivery_city}
          </Text>
          <Text size="sm">{t('quote.pickupOn', { date: formatDay(quote.pickup_date, lang) })}</Text>
          {quote.customer_reference && <Text size="sm">{quote.customer_reference}</Text>}
        </Paper>
        <Paper withBorder p="sm">
          <Title order={2} size="h5" mb={4}>
            {t('quote.goods')}
          </Title>
          <Table fz="sm" verticalSpacing={2}>
            <Table.Tbody>
              {(quote.goods ?? []).map((g, i) => (
                <Table.Tr key={i}>
                  <Table.Td>
                    {g.quantity} × {g.packaging}
                    {g.length_cm && g.width_cm && g.height_cm
                      ? ` · ${formatNumber(g.length_cm, lang)} × ${formatNumber(g.width_cm, lang)} × ${formatNumber(g.height_cm, lang)} cm`
                      : ''}
                  </Table.Td>
                  <Table.Td className="amount">{formatNumber(g.total_weight_kg, lang)} kg</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          {quote.chargeable_weight && (
            <Text size="sm" mt={4} data-testid="chargeable">
              {apiText(quote.chargeable_weight.explanation, lang)}
            </Text>
          )}
        </Paper>
      </SimpleGrid>

      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} data-testid="options">
        {options.map((o) => (
          <OptionCard
            key={o.quote_number}
            option={o}
            actions={
              <QuoteActions
                option={o}
                allowed={o.allowed_actions ?? []}
                target={
                  requestToken
                    ? { requestToken, quoteNo: o.quote_number }
                    : token
                      ? { token }
                      : { quoteNo: o.quote_number }
                }
              />
            }
          />
        ))}
      </SimpleGrid>

      {(quote.defaults_applied?.length ?? 0) > 0 && (
        <Paper withBorder p="sm">
          <Title order={2} size="h5" mb={4}>
            {t('quote.defaults')}
          </Title>
          <List size="sm">
            {quote.defaults_applied?.map((d) => (
              <List.Item key={d.field}>
                {d.field}: {d.value} ({d.source})
              </List.Item>
            ))}
          </List>
        </Paper>
      )}
      {(quote.warnings?.length ?? 0) > 0 && (
        <Paper withBorder p="sm">
          <Title order={2} size="h5" mb={4}>
            {t('quote.notes')}
          </Title>
          <List size="sm">
            {quote.warnings?.map((w) => (
              <List.Item key={w.code}>{apiText(w, lang)}</List.Item>
            ))}
          </List>
        </Paper>
      )}

      <Group justify="space-between" wrap="wrap">
        {customer && CHANGEABLE.includes(quote.status) && (
          <Button
            component={Link}
            to={`/request?replaces=${quote.quote_number}`}
            variant="light"
            data-testid="change-request"
          >
            {t('quote.change')}
          </Button>
        )}
        {customer && quote.status === 'EXPIRED' && (
          <Button component={Link} to={`/request?from=${quote.quote_number}`} variant="light">
            {t('quote.newRequest')}
          </Button>
        )}
      </Group>
    </Stack>
  );
}
