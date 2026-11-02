import {
  Alert,
  Box,
  Button,
  Grid,
  Group,
  List,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { useQueries } from '@tanstack/react-query';
import { ArrowRight, Link2, Pencil, Printer, ShieldCheck } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { apiGet } from '../../api/client';
import { useFormOptions } from '../../api/hooks';
import type { QuoteDetail } from '../../api/types';
import { BackLink } from '../../components/BackLink';
import { StatusBadge } from '../../components/StatusBadge';
import { PendingIllustration } from '../../graphics/Illustrations';
import { apiText } from '../../i18n';
import { formatDay } from '../../lib/dates';
import { formatNumber } from '../../lib/money';
import { OptionCard } from './OptionCard';
import { optionBadges, requestStatus } from './status';
import { QuoteActions } from './QuoteActions';
import { QuoteTimeline } from './QuoteTimeline';
import { WhyPrice } from './WhyPrice';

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
  const formOptions = useFormOptions();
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
  const badges = optionBadges(
    options,
    (level) => formOptions.data?.service_levels.find((s) => s.code === level)?.transit_days,
  );
  const overall = requestStatus(options);
  const waiting = options.every((o) => o.status === 'PENDING_APPROVAL');

  // Announce a status change (e.g. pending -> approved) to screen readers (aria-live).
  const previous = useRef(quote.status);
  const [announcement, setAnnouncement] = useState('');
  useEffect(() => {
    if (previous.current !== quote.status) {
      setAnnouncement(t('quote.statusChanged', { status: t(`status.${quote.status}`) }));
      previous.current = quote.status;
    }
  }, [quote.status, t]);

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}/guest/${requestToken}`);
      notifications.show({ color: 'green', message: t('request.guestResult.copied') });
    } catch {
      notifications.show({ color: 'orange', message: t('request.guestResult.copyFailed') });
    }
  };

  return (
    <Stack gap="lg">
      {back && (
        <Box className="no-print">
          <BackLink to={back.to} label={back.label} state={back.state} />
        </Box>
      )}
      <div aria-live="polite" className="visually-hidden" data-testid="announcement">
        {announcement}
      </div>

      <Grid gap="lg" align="stretch">
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Box className="surface" p="lg" h="100%">
            <Group justify="space-between" align="flex-start" wrap="wrap" gap="sm">
              <Stack gap={2}>
                <Text className="eyebrow">{t('quote.eyebrow')}</Text>
                <Title order={1} size="h2">
                  {t('quote.title', { no: quote.quote_number })}
                </Title>
                <Text c="dimmed" size="sm">
                  {t('quote.version', { v: quote.version })} ·{' '}
                  {t('quote.validUntil', { date: formatDay(quote.valid_until, lang) })}
                  {quote.customer_reference ? ` · ${quote.customer_reference}` : ''}
                </Text>
              </Stack>
              <StatusBadge status={overall} testId="request-status" />
            </Group>
            <Group gap="xs" mt="md" wrap="wrap">
              <Text fw={600}>
                {quote.pickup_plz} {quote.pickup_city}
              </Text>
              <ArrowRight size={16} aria-label={t('request.summary.to')} />
              <Text fw={600}>
                {quote.delivery_plz} {quote.delivery_city}
              </Text>
              <Text c="dimmed" size="sm">
                · {t('quote.pickupOn', { date: formatDay(quote.pickup_date, lang) })}
              </Text>
            </Group>
            <List size="sm" mt="xs" spacing={2} data-testid="goods">
              {(quote.goods ?? []).map((g, i) => (
                <List.Item key={i}>
                  {g.quantity} × {g.packaging}
                  {g.length_cm && g.width_cm && g.height_cm
                    ? ` · ${formatNumber(g.length_cm, lang)} × ${formatNumber(g.width_cm, lang)} × ${formatNumber(g.height_cm, lang)} cm`
                    : ''}
                  {` · ${formatNumber(g.total_weight_kg, lang)} kg`}
                </List.Item>
              ))}
            </List>
            {quote.chargeable_weight && (
              <Text size="sm" mt="xs" data-testid="chargeable">
                {apiText(quote.chargeable_weight.explanation, lang)}
              </Text>
            )}
          </Box>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Box className="surface" p="lg" h="100%">
            <QuoteTimeline options={options} />
          </Box>
        </Grid.Col>
      </Grid>

      {quote.messages.map((m) => (
        <Alert
          key={m.code}
          role="status"
          color={m.code === 'MESSAGE_FROM_PRICING' ? 'orange' : 'brand'}
          data-testid={`message-${m.code}`}
        >
          {apiText(m, lang)}
        </Alert>
      ))}

      {waiting && (
        <Group
          className="surface"
          p="lg"
          gap="lg"
          wrap="wrap"
          justify="center"
          data-testid="pending-view"
        >
          <PendingIllustration size={160} />
          <Stack gap={4} maw={480}>
            <Title order={2} size="h3">
              {t('quote.pendingTitle')}
            </Title>
            <Text>{t('quote.pending')}</Text>
            {formOptions.data?.review_target_hours && (
              <Text size="sm">
                {t('home.trust.checked', {
                  hours: formatNumber(formOptions.data.review_target_hours, lang),
                })}
              </Text>
            )}
            <Text size="sm" c="dimmed">
              {t('quote.pendingRefresh')}
            </Text>
          </Stack>
        </Group>
      )}

      <SimpleGrid
        cols={{ base: 1, sm: 2, lg: Math.min(Math.max(options.length, 2), 3) }}
        data-testid="options"
      >
        {options.map((o) => (
          <OptionCard
            key={o.quote_number}
            option={o}
            badges={badges[o.service_level]}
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

      <Group gap="xs" wrap="nowrap">
        <ShieldCheck
          size={18}
          color="var(--fq-success-text)"
          aria-hidden
          style={{ flex: 'none' }}
        />
        <Text size="sm" c="dimmed" data-testid="non-binding">
          {t('quote.nonBinding')}
        </Text>
      </Group>

      <Group gap="sm" wrap="wrap" className="no-print">
        {customer && CHANGEABLE.includes(quote.status) && (
          <Button
            component={Link}
            to={`/request?replaces=${quote.quote_number}`}
            variant="light"
            leftSection={<Pencil size={16} aria-hidden />}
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
        {requestToken && (
          <Button
            variant="default"
            leftSection={<Link2 size={16} aria-hidden />}
            onClick={() => void copyLink()}
            data-testid="copy-quote-link"
          >
            {t('request.guestResult.copy')}
          </Button>
        )}
        <Button
          variant="subtle"
          leftSection={<Printer size={16} aria-hidden />}
          onClick={() => window.print()}
        >
          {t('quote.print')}
        </Button>
      </Group>

      {!waiting && <WhyPrice options={options} />}

      {(quote.defaults_applied?.length ?? 0) > 0 && (
        <Box className="surface" p="md">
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
        </Box>
      )}
      {(quote.warnings?.length ?? 0) > 0 && (
        <Box className="surface" p="md">
          <Title order={2} size="h5" mb={4}>
            {t('quote.notes')}
          </Title>
          <List size="sm">
            {quote.warnings?.map((w) => (
              <List.Item key={w.code}>{apiText(w, lang)}</List.Item>
            ))}
          </List>
        </Box>
      )}
    </Stack>
  );
}
