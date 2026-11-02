import { Skeleton } from '@mantine/core';
import { lazy, Suspense } from 'react';
import type { PreviewRoute } from '../api/types';

const RouteMapImpl = lazy(() => import('./RouteMap'));

/** The route map with its outline in a separate chunk (not on the first page). */
export function RouteMap({ route, height = 260 }: { route: PreviewRoute; height?: number }) {
  return (
    <Suspense fallback={<Skeleton height={height} radius="md" />}>
      <RouteMapImpl route={route} height={height} />
    </Suspense>
  );
}
