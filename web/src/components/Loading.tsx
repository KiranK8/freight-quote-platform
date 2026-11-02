import { Group, Skeleton, Stack } from '@mantine/core';
import { useTranslation } from 'react-i18next';

/** Skeleton blocks in the shape of a page instead of a spinner (docs/design.md, Motion). */
export function Loading({ rows = 3 }: { rows?: number }) {
  const { t } = useTranslation();
  return (
    <Stack gap="md" py="md" aria-busy="true" data-testid="loading">
      <span className="visually-hidden" role="status">
        {t('common.loading')}
      </span>
      <Skeleton height={28} width="40%" radius="sm" />
      <Skeleton height={16} width="70%" radius="sm" />
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} height={96} radius="md" />
      ))}
    </Stack>
  );
}

/** Placeholder while a lazily loaded page arrives. */
export function PageSkeleton() {
  return <Loading rows={2} />;
}

/** Cards side by side while quote options load. */
export function CardsSkeleton({ count = 3 }: { count?: number }) {
  const { t } = useTranslation();
  return (
    <Group grow align="stretch" aria-busy="true" wrap="wrap">
      <span className="visually-hidden" role="status">
        {t('common.loading')}
      </span>
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} height={220} radius="md" miw={240} />
      ))}
    </Group>
  );
}
