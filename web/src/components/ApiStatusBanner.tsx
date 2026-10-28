import { Alert, Button, Group } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { isReachable, onReachableChange, reportReachable } from '../api/status';

/** Shown while the API cannot be reached; data already on the page stays visible. */
export function ApiStatusBanner() {
  const [reachable, setReachable] = useState(isReachable());
  const client = useQueryClient();
  const { t } = useTranslation();
  useEffect(() => onReachableChange(setReachable), []);
  if (reachable) return null;
  return (
    <Alert color="red" role="alert" data-testid="api-down" radius={0}>
      <Group justify="space-between" wrap="wrap">
        <span>{t('banner.down')}</span>
        <Button
          size="xs"
          variant="white"
          color="red"
          onClick={async () => {
            try {
              const r = await fetch('/api/ready', { credentials: 'omit' });
              if (r.ok) reportReachable(true);
            } catch {
              // still down
            }
            await client.refetchQueries({ type: 'active' });
          }}
        >
          {t('banner.retry')}
        </Button>
      </Group>
    </Alert>
  );
}
