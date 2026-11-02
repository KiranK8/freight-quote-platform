// The trailer floor (length from the rule TRUCK_LDM) with the loading metres of each goods
// line as the API measured them (POST /preview/measures). Shows space, never a price.
import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { formatNumber } from '../lib/money';

export interface FloorLine {
  ldm: string | number;
  quantity: number;
  packaging: string;
}

const W = 600;
const FLOOR_X = 60;
const FLOOR_W = W - FLOOR_X - 8;
const FLOOR_Y = 18;
const FLOOR_H = 64;

export function TruckFloor({
  lines,
  truckLdm,
  packagingName,
}: {
  lines: FloorLine[];
  truckLdm: string | number;
  packagingName: (code: string) => string;
}) {
  const { t, i18n } = useTranslation();
  const capacity = Number(truckLdm);
  const used = lines.reduce((s, l) => s + Number(l.ldm), 0);
  const fmt = (v: number | string) => formatNumber(v, i18n.language, 1);
  // each line starts where the loading metres of the lines before it end
  const end = FLOOR_X + FLOOR_W;
  const segments = lines.map((l, i) => {
    const before = lines.slice(0, i).reduce((s, x) => s + Number(x.ldm), 0);
    const start = Math.min(FLOOR_X + (before / capacity) * FLOOR_W, end);
    const w = Math.max(2, (Number(l.ldm) / capacity) * FLOOR_W);
    return { ...l, x: start, w: Math.min(w, end - start), i };
  });
  const summary = t('graphics.floorLabel', { used: fmt(used), total: fmt(capacity) });
  return (
    <figure style={{ margin: 0 }} data-testid="truck-floor">
      <svg viewBox={`0 0 ${W} 104`} width="100%" role="img" aria-label={summary}>
        {/* cab */}
        <path d="M8 34h34l10 14v34H8Z" fill="#0f2a44" />
        <rect x="16" y="40" width="20" height="12" rx="2" fill="#c9d6e5" />
        {/* floor with metre marks */}
        <rect x={FLOOR_X} y={FLOOR_Y} width={FLOOR_W} height={FLOOR_H} rx="4" fill="#e3e8ef" />
        {Array.from({ length: Math.floor(capacity) + 1 }, (_, m) => (
          <line
            key={m}
            x1={FLOOR_X + (m / capacity) * FLOOR_W}
            x2={FLOOR_X + (m / capacity) * FLOOR_W}
            y1={FLOOR_Y + FLOOR_H}
            y2={FLOOR_Y + FLOOR_H + (m % 5 === 0 ? 8 : 4)}
            stroke="#5b6776"
          />
        ))}
        {segments.map((s) => (
          <g key={s.i} className="fade-in">
            <rect
              x={s.x + 1}
              y={FLOOR_Y + 4}
              width={Math.max(s.w - 2, 1)}
              height={FLOOR_H - 8}
              rx="3"
              fill="#1f5fad"
            />
            {s.w > 70 && (
              <text
                x={s.x + s.w / 2}
                y={FLOOR_Y + FLOOR_H / 2 + 5}
                textAnchor="middle"
                fontSize="14"
                fontWeight="600"
                fill="#ffffff"
              >
                {`${s.quantity} × ${packagingName(s.packaging)}`}
              </text>
            )}
          </g>
        ))}
        <text x={FLOOR_X} y={FLOOR_Y + FLOOR_H + 22} fontSize="12" fill="#5b6776">
          0 m
        </text>
        <text
          x={FLOOR_X + FLOOR_W}
          y={FLOOR_Y + FLOOR_H + 22}
          fontSize="12"
          fill="#5b6776"
          textAnchor="end"
        >
          {`${fmt(capacity)} m`}
        </text>
      </svg>
      <Text component="figcaption" size="sm" ta="center" data-testid="truck-ldm">
        {summary}
        {used > capacity && (
          <Text span c="var(--fq-warning-text)" fw={600}>
            {' '}
            · {t('graphics.overTruck')}
          </Text>
        )}
      </Text>
    </figure>
  );
}
