import { Alert, Button, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { ApiError } from '../api/client';
import { errorMessage } from '../api/errors';

/** An error with the text from the API, the X-Request-ID for support and a retry. */
export function ErrorAlert({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t, i18n } = useTranslation();
  const api = error instanceof ApiError ? error : null;
  return (
    <Alert
      color="red"
      role="alert"
      title={errorMessage(error, t, i18n.language)}
      data-testid="error"
    >
      <Stack gap={4}>
        {api?.requestId && (
          <Text size="xs" c="dimmed">
            {t('common.requestId', { id: api.requestId })}
          </Text>
        )}
        {api?.errorId && (
          <Text size="xs" c="dimmed">
            {t('common.errorId', { id: api.errorId })}
          </Text>
        )}
        {onRetry && (
          <Button size="xs" variant="light" color="red" onClick={onRetry} w="fit-content">
            {t('common.retry')}
          </Button>
        )}
      </Stack>
    </Alert>
  );
}
