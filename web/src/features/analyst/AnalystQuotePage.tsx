import {
  Alert,
  Badge,
  Box,
  Button,
  Code,
  Grid,
  Group,
  List,
  Modal,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { ApiError } from '../../api/client';
import { errorMessage } from '../../api/errors';
import { useAnalystActions, useAnalystQuote, useAnalystRequest } from '../../api/hooks';
import type { AnalystOption } from '../../api/types';
import { BackLink } from '../../components/BackLink';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { NotFoundPage } from '../../components/SimplePages';
import { StatusBadge } from '../../components/StatusBadge';
import { usePageTitle } from '../../components/usePageTitle';
import { formatDay, formatTimestamp } from '../../lib/dates';
import { formatMoney, formatNumber } from '../../lib/money';
import { OptionCard } from '../quote/OptionCard';
import { HistoryBar } from './HistoryBar';
import { MarginGauge } from './MarginGauge';

/** One option as the analyst sees it: the customer's card plus cost, margin, history. */
export function AnalystOptionCard({ option }: { option: AnalystOption }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  return (
    <Stack gap="xs">
      <OptionCard option={option} stretch={false} />
      <Box className="surface" p="md">
        <SimpleGrid cols={3} spacing="xs" mb="sm">
          <Stack gap={0}>
            <Text size="xs" c="dimmed">
              {t('analyst.cost')}
            </Text>
            <Text fw={600}>{formatMoney(option.cost_eur, lang)}</Text>
          </Stack>
          <Stack gap={0}>
            <Text size="xs" c="dimmed">
              {t('analyst.margin')}
            </Text>
            <Text fw={600}>
              {option.margin_pct === null ? '-' : `${formatNumber(option.margin_pct, lang, 2)} %`}
            </Text>
          </Stack>
          <Stack gap={0}>
            <Text size="xs" c="dimmed">
              {option.service_type}
            </Text>
            <Text fw={600}>
              {option.zone ? `Zone ${option.zone} · ` : ''}
              {formatNumber(option.road_km, lang)} km
            </Text>
          </Stack>
        </SimpleGrid>
        {option.decision_reasons.length > 0 && <ReasonChips reasons={option.decision_reasons} />}
        <Text size="sm" fw={600} mt="sm">
          {t('analyst.history')}
        </Text>
        <HistoryBar history={option.history} testId="option-history" />
      </Box>
    </Stack>
  );
}

/** The engine's review reasons as chips with their explanation. */
function ReasonChips({
  reasons,
  testId,
}: {
  reasons: { code: string; message_en: string }[];
  testId?: string;
}) {
  return (
    <Stack gap={4} data-testid={testId}>
      {reasons.map((r) => (
        <Group key={r.code} gap="xs" wrap="nowrap" align="flex-start">
          <Badge size="sm" variant="light" color="orange" radius="sm" style={{ flex: 'none' }}>
            {r.code}
          </Badge>
          <Text size="xs">{r.message_en}</Text>
        </Group>
      ))}
    </Stack>
  );
}

export default function AnalystQuotePage() {
  const { quoteNo = '' } = useParams();
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  usePageTitle(t('quote.title', { no: quoteNo }));
  const quote = useAnalystQuote(quoteNo);
  const request = useAnalystRequest(quote.data?.request_id);
  const actions = useAnalystActions(quoteNo);
  const [approving, setApproving] = useState(false);
  const [repricing, setRepricing] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState('');
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState('');

  if (quote.isLoading) return <Loading />;
  if (quote.error instanceof ApiError && quote.error.status === 404) return <NotFoundPage />;
  if (quote.error || !quote.data)
    return <ErrorAlert error={quote.error} onRetry={() => void quote.refetch()} />;
  const q = quote.data;
  const pending = q.status === 'PENDING_APPROVAL';
  const open = ['SHOWN', 'PENDING_APPROVAL', 'APPROVED'].includes(q.status);
  const done = (text: string) => notifications.show({ color: 'green', message: text });
  const failed = (error: unknown) => {
    // 409: another analyst acted first (or the quote expired) - show it and reload
    const conflict = error instanceof ApiError && error.status === 409;
    notifications.show({
      color: conflict ? 'orange' : 'red',
      message: conflict
        ? `${t('analyst.conflict')} ${errorMessage(error, t, lang)}`
        : errorMessage(error, t, lang),
    });
    void quote.refetch();
  };
  const options = request.data?.options.filter((o) => o.version === q.version) ?? [];
  return (
    <Stack gap="lg">
      <BackLink to="/analyst" label={t('back.queue')} />
      <Grid gap="lg" align="stretch">
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Box className="surface" p="lg" h="100%">
            <Group justify="space-between" wrap="wrap" align="flex-start">
              <Stack gap={2}>
                <Text className="eyebrow">{t('analyst.review')}</Text>
                <Title order={1} size="h2">
                  {t('quote.title', { no: q.quote_number })} ·{' '}
                  {t('quote.version', { v: q.version })}
                </Title>
                <Text c="dimmed">
                  {t('analyst.customer')} {q.customer_id ?? '-'} · {q.service_type} · {q.pickup_plz}{' '}
                  → {q.delivery_plz} ·{' '}
                  {t('quote.pickupOn', { date: formatDay(q.pickup_date, lang) })}
                </Text>
              </Stack>
              <StatusBadge status={q.status} />
            </Group>
            {q.decision_reasons.length > 0 && (
              <Box mt="md">
                <ReasonChips reasons={q.decision_reasons} testId="decision-reasons" />
              </Box>
            )}
            <Group mt="md">
              {pending && (
                <Button onClick={() => setApproving(true)} data-testid="approve">
                  {t('analyst.approve')}
                </Button>
              )}
              {pending && (
                <Button
                  color="red"
                  variant="light"
                  onClick={() => setRejecting(true)}
                  data-testid="reject"
                >
                  {t('analyst.reject')}
                </Button>
              )}
              {open && (
                <Button variant="default" onClick={() => setRepricing(true)} data-testid="reprice">
                  {t('analyst.reprice')}
                </Button>
              )}
            </Group>
          </Box>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Stack className="surface" p="lg" h="100%" gap="sm" align="center" justify="center">
            <MarginGauge margin={q.margin_pct} minimum={q.min_margin_pct} />
            <Box w="100%">
              <HistoryBar history={q.history} />
            </Box>
          </Stack>
        </Grid.Col>
      </Grid>
      <Title order={2} size="h4">
        {t('analyst.options')}
      </Title>
      {request.error && <ErrorAlert error={request.error} />}
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        {options.length
          ? options.map((o) => (
              <AnalystOptionCard key={o.quote_number ?? o.service_level} option={o} />
            ))
          : null}
      </SimpleGrid>
      {request.data && (
        <Box className="surface" p="md">
          <Text fw={600}>{t('analyst.trace')}</Text>
          <Code
            block
            data-testid="trace"
            // a wide trace scrolls: reachable by keyboard (WCAG 2.1.1)
            tabIndex={0}
            aria-label={t('analyst.trace')}
          >
            {request.data.trace_summary.join('\n')}
          </Code>
        </Box>
      )}
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Box className="surface" p="md">
          <Text fw={600}>{t('analyst.events')}</Text>
          <Table fz="sm">
            <Table.Tbody>
              {q.events.map((e, i) => (
                <Table.Tr key={i}>
                  <Table.Td>{formatTimestamp(e.at, lang)}</Table.Td>
                  <Table.Td>{e.event}</Table.Td>
                  <Table.Td>{e.user_id ?? ''}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Box>
        <Box className="surface" p="md">
          <Text fw={600}>{t('analyst.versions')}</Text>
          <List size="sm">
            {q.versions.map((v) => (
              <List.Item key={v.version}>
                {t('quote.version', { v: v.version })}: {t(`status.${v.status}`)}
              </List.Item>
            ))}
          </List>
        </Box>
      </SimpleGrid>
      {q.messages.map((m) => (
        <Alert key={m.code} color="brand">
          {lang.startsWith('en') ? m.message_en : m.message_de}
        </Alert>
      ))}

      <Modal
        opened={repricing}
        onClose={() => setRepricing(false)}
        title={t('analyst.reprice')}
        centered
      >
        <Stack>
          <Text size="sm">{t('analyst.repriceText')}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setRepricing(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              loading={actions.reprice.isPending}
              data-testid="confirm-reprice"
              onClick={() =>
                actions.reprice.mutate(undefined, {
                  onSuccess: (r) => done(t('analyst.repriceDone', { v: r.data.version })),
                  onError: failed,
                  onSettled: () => setRepricing(false),
                })
              }
            >
              {t('analyst.reprice')}
            </Button>
          </Group>
        </Stack>
      </Modal>
      <Modal
        opened={approving}
        onClose={() => setApproving(false)}
        title={t('analyst.approve')}
        centered
      >
        <Stack>
          <TextInput
            label={t('analyst.approveNote')}
            value={note}
            onChange={(e) => setNote(e.currentTarget.value)}
          />
          <Button
            loading={actions.approve.isPending}
            data-testid="confirm-approve"
            onClick={() =>
              actions.approve.mutate(note.trim() || null, {
                onSuccess: () => done(t('analyst.approveDone')),
                onError: failed,
                onSettled: () => setApproving(false),
              })
            }
          >
            {t('analyst.approve')}
          </Button>
        </Stack>
      </Modal>
      <Modal
        opened={rejecting}
        onClose={() => setRejecting(false)}
        title={t('analyst.reject')}
        centered
      >
        <Stack
          component="form"
          onSubmit={(e) => {
            e.preventDefault();
            if (!reason.trim() || !message.trim()) return;
            actions.reject.mutate(
              { reason: reason.trim(), customer_message: message.trim() },
              {
                onSuccess: () => done(t('analyst.rejectDone')),
                onError: failed,
                onSettled: () => setRejecting(false),
              },
            );
          }}
        >
          <TextInput
            label={t('analyst.rejectReason')}
            required
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            data-testid="reject-reason"
          />
          <Textarea
            label={t('analyst.rejectMessage')}
            required
            minRows={3}
            autosize
            value={message}
            onChange={(e) => setMessage(e.currentTarget.value)}
            data-testid="reject-message"
          />
          <Button
            type="submit"
            color="red"
            loading={actions.reject.isPending}
            disabled={!reason.trim() || !message.trim()}
            data-testid="confirm-reject"
          >
            {t('analyst.reject')}
          </Button>
        </Stack>
      </Modal>
    </Stack>
  );
}
