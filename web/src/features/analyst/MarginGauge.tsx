import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { formatNumber } from '../../lib/money';

/** Half-circle gauge: this quote's margin against the policy minimum (both from the API).
 *  Only the drawing scale is computed here. */
export function MarginGauge({
  margin,
  minimum,
}: {
  margin: string | number | null | undefined;
  minimum: string | number | null | undefined;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  if (margin === null || margin === undefined) {
    return <Text size="sm">{t('analyst.marginNone')}</Text>;
  }
  const m = Number(margin);
  const min = minimum === null || minimum === undefined ? null : Number(minimum);
  // scale from 0 (or a negative margin) to a little above the larger of margin and minimum
  const lo = Math.min(0, m);
  const hi = Math.max(m, min ?? 0, 10) * 1.5;
  const angle = (v: number) => Math.PI * (1 - (Math.min(Math.max(v, lo), hi) - lo) / (hi - lo));
  const point = (v: number, r: number) => [
    60 + r * Math.cos(angle(v)),
    60 - r * Math.sin(angle(v)),
  ];
  const arc = (from: number, to: number) => {
    const [x1, y1] = point(from, 48);
    const [x2, y2] = point(to, 48);
    return `M${x1} ${y1}A48 48 0 0 1 ${x2} ${y2}`;
  };
  const [nx, ny] = point(m, 40);
  const below = min !== null && m < min;
  const label = t('analyst.marginGauge', {
    margin: formatNumber(m, lang, 2),
    minimum: min === null ? '–' : formatNumber(min, lang, 1),
  });
  return (
    <figure style={{ margin: 0, textAlign: 'center' }} data-testid="margin-gauge">
      <svg
        viewBox="0 0 120 70"
        width="100%"
        style={{ maxWidth: 220 }}
        role="img"
        aria-label={label}
      >
        <path d={arc(lo, hi)} fill="none" stroke="#e3e8ef" strokeWidth="10" />
        {min !== null && (
          <>
            <path d={arc(lo, min)} fill="none" stroke="#c2413b" strokeWidth="10" opacity="0.85" />
            <path d={arc(min, hi)} fill="none" stroke="#2e9e5b" strokeWidth="10" opacity="0.85" />
          </>
        )}
        <line
          x1="60"
          y1="60"
          x2={nx}
          y2={ny}
          stroke="#0f2a44"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <circle cx="60" cy="60" r="4" fill="#0f2a44" />
      </svg>
      <Text
        component="figcaption"
        size="sm"
        fw={600}
        c={below ? 'var(--fq-danger)' : 'var(--fq-success-text)'}
        data-testid="margin"
      >
        {label}
      </Text>
    </figure>
  );
}
