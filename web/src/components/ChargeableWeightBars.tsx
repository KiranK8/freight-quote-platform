import { Box, Group, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { ChargeableWeight } from '../api/types';
import { apiText } from '../i18n';
import { formatNumber } from '../lib/money';

/** The three weights the engine compared, as bars; the highest one is charged. The API's
 *  sentence is shown below for screen readers and for the exact figures. */
export function ChargeableWeightBars({ weight }: { weight: ChargeableWeight }) {
  const { t, i18n } = useTranslation();
  const rows = [
    ['ACTUAL', weight.actual_kg],
    ['VOLUME', weight.volume_weight_kg],
    ['LDM', weight.ldm_weight_kg],
  ] as const;
  const max = Math.max(...rows.map(([, v]) => Number(v)), 1);
  return (
    <Stack gap={6} data-testid="chargeable-weight">
      {rows.map(([basis, kg]) => {
        const charged = basis === weight.basis;
        return (
          <Box key={basis}>
            <Group justify="space-between" gap="xs" wrap="nowrap">
              <Text size="xs" fw={charged ? 700 : 500} c={charged ? undefined : 'dimmed'}>
                {t(`graphics.weight.${basis}`)}
              </Text>
              <Text size="xs" className="amount" fw={charged ? 700 : 500}>
                {formatNumber(kg, i18n.language)} kg
              </Text>
            </Group>
            <Box
              aria-hidden
              h={8}
              mt={2}
              style={{
                borderRadius: 4,
                background: 'var(--fq-border)',
                overflow: 'hidden',
              }}
            >
              <Box
                h="100%"
                w={`${(Number(kg) / max) * 100}%`}
                style={{
                  background: charged ? 'var(--fq-primary)' : 'var(--fq-input-border)',
                  transition: 'width var(--fq-normal) var(--fq-ease)',
                }}
              />
            </Box>
          </Box>
        );
      })}
      <Text size="sm" mt={4}>
        {apiText(weight.explanation, i18n.language)}
      </Text>
    </Stack>
  );
}
