// API error field paths (contract: "pickup.date", "lines[0].height_cm") -> the form field
// and the step it is on, so an error from the server lands where the user can fix it.
import type { StepKey } from './model';

const LINE_FIELDS: Record<string, string> = {
  quantity: 'quantity',
  packaging: 'packaging',
  length_cm: 'length',
  width_cm: 'width',
  height_cm: 'height',
  weight_per_unit_kg: 'weight',
  total_weight_kg: 'weight',
  stackable: 'stackable',
  description: 'description',
};

const FIELDS: Record<string, [string, StepKey]> = {
  customer_reference: ['customerReference', 'who'],
  'guest.company': ['guest.company', 'who'],
  'guest.name': ['guest.name', 'who'],
  'guest.email': ['guest.email', 'who'],
  'guest.phone': ['guest.phone', 'who'],
  'pickup.plz': ['pickup.plz', 'route'],
  'pickup.city': ['pickup.city', 'route'],
  'pickup.date': ['pickup.date', 'route'],
  'pickup.time_window': ['pickup.timeWindow', 'route'],
  'delivery.plz': ['delivery.plz', 'route'],
  'delivery.date': ['delivery.date', 'route'],
  'delivery.deadline': ['delivery.deadline', 'route'],
  lines: ['lines', 'goods'],
  service_levels: ['serviceLevels', 'service'],
  fixed_date: ['fixedDate', 'service'],
  fixed_time: ['fixedTime', 'service'],
  'adr.un_numbers': ['unNumbers', 'service'],
  adr: ['unNumbers', 'service'],
  goods_value_eur: ['goodsValue', 'service'],
  insurance_requested: ['insurance', 'service'],
  notes: ['notes', 'service'],
  terms_accepted: ['termsAccepted', 'review'],
};

export interface MappedField {
  name: string | null; // react-hook-form field name; null = whole request
  step: StepKey;
}

export function mapApiField(path: string | null | undefined): MappedField {
  if (!path) return { name: null, step: 'review' };
  const line = /^lines\[(\d+)\](?:\.(\w+))?$/.exec(path);
  if (line) {
    const field = line[2] ? LINE_FIELDS[line[2]] : undefined;
    return { name: field ? `lines.${line[1]}.${field}` : 'lines', step: 'goods' };
  }
  if (path.startsWith('service_levels')) return { name: 'serviceLevels', step: 'service' };
  if (path.startsWith('extras.')) return { name: path, step: 'service' };
  const found = FIELDS[path];
  return found ? { name: found[0], step: found[1] } : { name: null, step: 'review' };
}
