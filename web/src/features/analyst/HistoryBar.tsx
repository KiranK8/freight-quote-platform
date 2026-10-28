import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { AnalystHistory } from '../../api/types';
import { formatNumber } from '../../lib/money';

/** Price comparison bar: the band p10-p90 of past shipments, the median and this quote's
 *  value - all numbers as the API returns them. Only the drawing scale is computed here
 *  (the range of these numbers plus some space), no price. */
export function HistoryBar({ history }: { history: AnalystHistory }) {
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
  const x = (v: number) => ((v - min) / (max - min)) * 100;
  const label = t('analyst.historyLegend', {
    p10: formatNumber(history.p10, lang, 2),
    median: formatNumber(history.median, lang, 2),
    p90: formatNumber(history.p90, lang, 2),
    value: formatNumber(history.value, lang, 2),
    n: history.n,
  });
  return (
    <figure style={{ margin: 0 }} data-testid="history-bar">
      <svg
        viewBox="0 0 100 24"
        width="100%"
        height="48"
        role="img"
        aria-label={label}
        preserveAspectRatio="none"
      >
        <line x1="0" y1="12" x2="100" y2="12" stroke="#adb5bd" strokeWidth="0.5" />
        <rect x={x(p10)} y="6" width={x(p90) - x(p10)} height="12" fill="#a5d8ff" />
        <line x1={x(median)} y1="4" x2={x(median)} y2="20" stroke="#1864ab" strokeWidth="0.8" />
        {value !== null && value !== undefined && (
          <polygon
            points={`${x(value) - 1.5},0 ${x(value) + 1.5},0 ${x(value)},5`}
            fill="#c92a2a"
          />
        )}
      </svg>
      <figcaption>
        <Text size="xs">
          {label} · {history.verdict}{' '}
          {history.scope ? `(${history.scope}, ${history.compared})` : ''}
        </Text>
      </figcaption>
    </figure>
  );
}
