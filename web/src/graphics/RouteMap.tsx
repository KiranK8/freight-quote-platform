// Route mini-map: the bundled Germany outline (Natural Earth, public domain) with the
// pickup and delivery points at the coordinates the API returns. No tiles, no map service.
// Loaded lazily (src/graphics/lazy.ts) so the first page stays small.
import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { PreviewRoute } from '../api/types';
import { formatNumber } from '../lib/money';
import { GERMANY_PATH, PROJECTION, VIEW_HEIGHT, VIEW_WIDTH } from './germanyOutline';

const PAD = 24;

function place(lat: string | number, lon: string | number): [number, number] {
  const k = Math.cos((PROJECTION.lat0 * Math.PI) / 180);
  return [
    PAD + (Number(lon) - PROJECTION.lonMin) * k * PROJECTION.scale,
    PAD + (PROJECTION.latMax - Number(lat)) * PROJECTION.scale,
  ];
}

export default function RouteMap({
  route,
  height = 260,
}: {
  route: PreviewRoute;
  height?: number;
}) {
  const { t, i18n } = useTranslation();
  const [x1, y1] = place(route.pickup.lat, route.pickup.lon);
  const [x2, y2] = place(route.delivery.lat, route.delivery.lon);
  // a gentle curve: the control point beside the middle of the straight line
  const mx = (x1 + x2) / 2 + (y2 - y1) * 0.15;
  const my = (y1 + y2) / 2 - (x2 - x1) * 0.15;
  const km = formatNumber(route.road_km, i18n.language);
  const from = `${route.pickup.plz} ${route.pickup.city ?? ''}`.trim();
  const to = `${route.delivery.plz} ${route.delivery.city ?? ''}`.trim();
  const label = (x: number, y: number, text: string) => {
    const right = x < VIEW_WIDTH / 2 + PAD;
    return (
      <text
        x={right ? x + 12 : x - 12}
        y={y + 4}
        textAnchor={right ? 'start' : 'end'}
        fontSize="15"
        fontWeight="600"
        fill="#1b2430"
        stroke="#ffffff"
        strokeWidth="4"
        paintOrder="stroke"
      >
        {text}
      </text>
    );
  };
  return (
    <figure style={{ margin: 0 }} data-testid="route-map">
      <svg
        viewBox={`0 0 ${VIEW_WIDTH + 2 * PAD} ${VIEW_HEIGHT + 2 * PAD}`}
        height={height}
        width="100%"
        role="img"
        aria-label={t('graphics.routeLabel', { from, to, km })}
      >
        <path
          d={GERMANY_PATH}
          transform={`translate(${PAD} ${PAD})`}
          fill="#ffffff"
          stroke="#8a96a5"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
        <path
          className="route-line"
          d={`M${x1} ${y1}Q${mx} ${my} ${x2} ${y2}`}
          pathLength={1000}
          fill="none"
          stroke="#14a3a3"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <circle cx={x1} cy={y1} r="8" fill="#1f5fad" stroke="#ffffff" strokeWidth="3" />
        <circle cx={x2} cy={y2} r="8" fill="#0f2a44" stroke="#ffffff" strokeWidth="3" />
        {label(x1, y1, route.pickup.plz)}
        {label(x2, y2, route.delivery.plz)}
      </svg>
      <Text component="figcaption" size="sm" ta="center" c="dimmed">
        {from} → {to} ·{' '}
        <Text span fw={600} c="var(--fq-text)" data-testid="route-km">
          {t('graphics.roadKm', { km })}
        </Text>
      </Text>
    </figure>
  );
}
