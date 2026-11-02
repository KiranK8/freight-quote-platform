import { useDebouncedValue } from '@mantine/hooks';
import { useMemo } from 'react';
import { useFormContext, useWatch } from 'react-hook-form';
import { usePreviewMeasures } from '../../api/hooks';
import type { PreviewMeasuresBody } from '../../api/types';
import { type FormValues, type LineValues, toLine } from './model';

const PLZ = /^\d{5}$/;
const DEBOUNCE_MS = 500;

const complete = (l: LineValues) =>
  !!l.packaging &&
  typeof l.quantity === 'number' &&
  l.quantity > 0 &&
  typeof l.weight === 'number' &&
  l.weight > 0 &&
  typeof l.height === 'number' &&
  l.height > 0;

/** Measures and route of what has been entered so far (POST /preview/measures, no price):
 *  asked 500 ms after the last change. Goods lines are sent once every line is complete,
 *  the route once both postcodes are there (route only before the goods step). Components
 *  using it share one cached answer. */
export function useRequestPreview() {
  const { control } = useFormContext<FormValues>();
  const [lines, pickup, delivery, dedicated] = useWatch({
    control,
    name: ['lines', 'pickup.plz', 'delivery.plz', 'dedicatedTruck'],
  });
  const key = useMemo(() => {
    const goods = !!lines?.length && lines.every(complete);
    const route = PLZ.test(pickup ?? '') && PLZ.test(delivery ?? '');
    if (!goods && !route) return null;
    const body: PreviewMeasuresBody = {
      lines: goods ? lines.map(toLine) : [],
      pickup_plz: route ? pickup : null,
      delivery_plz: route ? delivery : null,
      dedicated_truck: !!dedicated,
    };
    return JSON.stringify(body);
  }, [lines, pickup, delivery, dedicated]);
  const [debounced] = useDebouncedValue(key, DEBOUNCE_MS);
  const body = useMemo(
    () => (debounced ? (JSON.parse(debounced) as PreviewMeasuresBody) : null),
    [debounced],
  );
  const query = usePreviewMeasures(body);
  // an old answer stays visible while the next one loads, never after everything was cleared
  return key === null ? null : (query.data ?? null);
}
