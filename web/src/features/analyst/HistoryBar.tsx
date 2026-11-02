import { Badge, Group, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { AnalystHistory } from '../../api/types';
import { formatNumber } from '../../lib/money';

const VERDICT_COLOR: Record<string, string> = { WITHIN: 'green', BELOW: 'orange', ABOVE: 'orange' };

/** Price comparison bar: the band p10-p90 of past shipments, the median and this quote's
 *  value - all numbers as the API returns them. Only the drawing scale is computed here
 *  (the range of these numbers plus some space), no price. */
export function HistoryBar({
  history,
  testId = 'history-bar',
}: {
  history: AnalystHistory;
  testId?: string;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const values = [history.p10, history.median, history.p90, history.value].map((v) =>
    v === null || v === undefined ? null : Number(v),
  );
  const [p10, median, p90, value] = values;
  if (
    p10 === null ||
    p90 === null ||
    median === null ||
    p10 === undefined ||
    p90 === undefined ||
    median === undefined
  ) {
    return <Text size="sm">{t('analyst.historyNone')}</Text>;
  }
  const known = values.filter((v): v is number => v !== null && v !== undefined);
  const lo = Math.min(...known);
  const hi = Math.max(...known);
  const pad = (hi - lo) * 0.15 || 1;
  const min = lo - pad;
  const max = hi + pad;
  const x = (v: number) => 4 + ((v - min) / (max - min)) * 192;
  const label = t('analyst.historyLegend', {
    p10: formatNumber(history.p10, lang, 2),
    median: formatNumber(history.median, lang, 2),
    p90: formatNumber(history.p90, lang, 2),
    value: formatNumber(history.value, lang, 2),
    n: history.n,
  });
  const small = { fontSize: 7, fill: '#5b6776' };
  return (
    <figure style={{ margin: 0 }} data-testid={testId}>
      <svg viewBox="0 0 200 48" width="100%" role="img" aria-label={label}>
        <line x1="4" y1="24" x2="196" y2="24" stroke="#8a96a5" strokeWidth="1" />
        <rect
          x={x(p10)}
          y="16"
          width={x(p90) - x(p10)}
          height="16"
          rx="3"
          fill="#e8f0fa"
          stroke="#1f5fad"
          strokeWidth="1"
        />
        <line x1={x(median)} y1="13" x2={x(median)} y2="35" stroke="#0f2a44" strokeWidth="2" />
        <text x={x(p10)} y="44" textAnchor="middle" {...small}>
          p10
        </text>
        <text x={x(median)} y="44" textAnchor="middle" {...small}>
          {t('analyst.median')}
        </text>
        <text x={x(p90)} y="44" textAnchor="middle" {...small}>
          p90
        </text>
        {value !== null && value !== undefined && (
          <g>
            <polygon points={`${x(value) - 5},2 ${x(value) + 5},2 ${x(value)},11`} fill="#c2413b" />
            <line x1={x(value)} y1="11" x2={x(value)} y2="36" stroke="#c2413b" strokeWidth="1.5" />
          </g>
        )}
      </svg>
      <Group component="figcaption" gap="xs" wrap="wrap">
        <Badge
          variant="light"
          radius="sm"
          color={VERDICT_COLOR[history.verdict ?? ''] ?? 'gray'}
          styles={{ label: { textTransform: 'none' } }}
        >
          {history.verdict}
        </Badge>
        <Text size="xs">
          {label} {history.scope ? `· ${history.scope}, ${history.compared}` : ''}
        </Text>
      </Group>
    </figure>
  );
}
