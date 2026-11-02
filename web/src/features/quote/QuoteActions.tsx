import { Button, Group, Modal, Select, Stack, Text, Textarea } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiDownload } from '../../api/client';
import { errorMessage } from '../../api/errors';
import { quoteBase, type QuoteTarget, useFormOptions, useQuoteActions } from '../../api/hooks';
import type { DeclineReason } from '../../api/types';
import { formatMoney } from '../../lib/money';
import type { OptionView } from './OptionCard';

/** Buttons come only from allowed_actions (decision 112): the API decides what is
 *  possible, the page never guesses from the status. PDF/Excel (decision 120) are
 *  downloaded with the login header and saved under the API's file name. */
export function QuoteActions({
  option,
  allowed,
  target,
}: {
  option: OptionView;
  allowed: string[];
  target: QuoteTarget;
}) {
  const { t, i18n } = useTranslation();
  const { accept, decline } = useQuoteActions(target);
  const options = useFormOptions();
  const [confirm, setConfirm] = useState(false);
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState<DeclineReason>('PRICE');
  const [text, setText] = useState('');
  const lang = i18n.language;
  const level = options.data?.service_levels.find((s) => s.code === option.service_level);
  const levelName = level
    ? lang.startsWith('en')
      ? level.name_en
      : level.name_de
    : option.service_level;
  const failed = (error: unknown) =>
    notifications.show({
      color: error instanceof ApiError && error.status === 409 ? 'orange' : 'red',
      message: errorMessage(error, t, lang),
    });
  if (!allowed.length) return null;
  const download = (kind: 'pdf' | 'xlsx') => {
    if (!option.quote_number) return;
    const path = `${quoteBase(target)}/${kind}`;
    const language = lang.startsWith('en') ? 'en' : 'de';
    apiDownload(`${path}?lang=${language}`, `${option.quote_number}.${kind}`).catch(failed);
  };
  return (
    <>
      <Group gap="xs" className="no-print">
        {allowed.includes('ACCEPT') && (
          <Button onClick={() => setConfirm(true)} data-testid={`accept-${option.service_level}`}>
            {t('quote.accept')}
          </Button>
        )}
        {allowed.includes('DECLINE') && (
          <Button
            variant="default"
            onClick={() => setDeclining(true)}
            data-testid={`decline-${option.service_level}`}
          >
            {t('quote.decline')}
          </Button>
        )}
        {allowed.includes('DOWNLOAD_PDF') && (
          <Button
            variant="default"
            onClick={() => download('pdf')}
            data-testid={`pdf-${option.service_level}`}
          >
            {t('quote.pdf')}
          </Button>
        )}
        {allowed.includes('DOWNLOAD_XLSX') && (
          <Button
            variant="default"
            onClick={() => download('xlsx')}
            data-testid={`xlsx-${option.service_level}`}
          >
            {t('quote.xlsx')}
          </Button>
        )}
      </Group>
      <Modal opened={confirm} onClose={() => setConfirm(false)} title={t('quote.accept')} centered>
        <Stack>
          <Text>
            {t('quote.acceptConfirm', {
              level: levelName,
              gross: formatMoney(option.gross_eur, lang),
            })}
          </Text>
          <Text size="sm" c="dimmed">
            {t('quote.acceptNote')}
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirm(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              loading={accept.isPending}
              data-testid="confirm-accept"
              onClick={() =>
                accept.mutate(option.service_level, {
                  onSuccess: () =>
                    notifications.show({ color: 'green', message: t('quote.acceptDone') }),
                  onError: failed,
                  onSettled: () => setConfirm(false),
                })
              }
            >
              {t('quote.accept')}
            </Button>
          </Group>
        </Stack>
      </Modal>
      <Modal
        opened={declining}
        onClose={() => setDeclining(false)}
        title={t('quote.declineTitle')}
        centered
      >
        <Stack>
          <Select
            label={t('quote.declineReason')}
            value={reason}
            allowDeselect={false}
            onChange={(v) => setReason((v ?? 'OTHER') as DeclineReason)}
            data={(options.data?.decline_reasons ?? []).map((r) => ({
              value: r.code,
              label: lang.startsWith('en') ? r.name_en : r.name_de,
            }))}
            data-testid="decline-reason"
          />
          <Textarea
            label={t('quote.declineText')}
            value={text}
            onChange={(e) => setText(e.currentTarget.value)}
            maxLength={1000}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setDeclining(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              loading={decline.isPending}
              data-testid="confirm-decline"
              onClick={() =>
                decline.mutate(
                  { reason, text: text.trim() || null },
                  {
                    onSuccess: () => notifications.show({ message: t('quote.declineDone') }),
                    onError: failed,
                    onSettled: () => setDeclining(false),
                  },
                )
              }
            >
              {t('quote.decline')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}
