// The request form's values, its rules and the translation to and from the API body.
// No price is calculated here: the form only collects what the API needs.
import { z } from 'zod';
import type { GoodsLine, QuoteRequestBody } from '../../api/types';
import { isIsoDay } from '../../lib/dates';
import { offeredLevels } from '../../siteConfig';

export const STEPS = ['who', 'route', 'goods', 'service', 'review'] as const;

/** One request id per form session (decision 111): kept when the same request is sent
 *  again after a network error, renewed after the API answered with errors. */
export class RequestIdKeeper {
  private id = crypto.randomUUID();
  get current(): string {
    return this.id;
  }
  renew(): void {
    this.id = crypto.randomUUID();
  }
}
export type StepKey = (typeof STEPS)[number];

const optionalNumber = z.union([z.number(), z.literal('')]);
const positive = (v: number | '') => v === '' || v > 0;

export const lineSchema = z.object({
  quantity: optionalNumber.refine((v) => v !== '' && v > 0, 'errors.positive'),
  packaging: z.string().min(1, 'errors.required'),
  length: optionalNumber.refine(positive, 'errors.positive'),
  width: optionalNumber.refine(positive, 'errors.positive'),
  // the height decides the volume weight: always asked for (phase 11 design round)
  height: optionalNumber.refine((v) => v !== '' && v > 0, 'errors.positive'),
  weightMode: z.enum(['TOTAL', 'PER_UNIT']),
  weight: optionalNumber.refine((v) => v !== '' && v > 0, 'errors.weight'),
  stackable: z.boolean(),
  description: z.string().max(200),
});

export const formSchema = z
  .object({
    isGuest: z.boolean(),
    customerReference: z.string().max(100),
    guest: z.object({
      company: z.string().max(200),
      name: z.string().max(200),
      email: z.string().max(254),
      phone: z.string().max(50),
    }),
    pickup: z.object({
      plz: z.string().regex(/^\d{5}$/, 'errors.location'),
      city: z.string().max(100),
      company: z.string().max(200),
      street: z.string().max(200),
      date: z.string().refine(isIsoDay, 'errors.required'),
      timeWindow: z
        .string()
        .refine(
          (v) => v === '' || /^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$/.test(v),
          'errors.timeWindow',
        ),
    }),
    delivery: z.object({
      plz: z.string().regex(/^\d{5}$/, 'errors.location'),
      city: z.string().max(100),
      company: z.string().max(200),
      street: z.string().max(200),
      date: z.string(),
      deadline: z.string(),
    }),
    lines: z.array(lineSchema).min(1),
    serviceLevels: z.array(z.string()),
    fixedDate: z.string(),
    fixedTime: z.string(),
    extras: z.object({
      tail_lift_pickup: z.boolean(),
      tail_lift_delivery: z.boolean(),
      avis: z.boolean(),
      pallet_exchange: z.boolean(),
    }),
    dedicatedTruck: z.boolean(),
    temperatureControlled: z.boolean(),
    adr: z.boolean(),
    unNumbers: z.string(),
    goodsValue: optionalNumber,
    insurance: z.boolean(),
    notes: z.string().max(2000),
    termsAccepted: z.boolean(),
  })
  .superRefine((v, ctx) => {
    const add = (path: (string | number)[], message: string) =>
      ctx.addIssue({ code: 'custom', path, message });
    if (v.isGuest) {
      if (!v.guest.email) add(['guest', 'email'], 'errors.required');
      else if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v.guest.email))
        add(['guest', 'email'], 'errors.email');
    }
    const fixed = v.serviceLevels.includes('FIXED_DAY') || v.serviceLevels.includes('FIXED_TIME');
    if (fixed && !isIsoDay(v.fixedDate)) add(['fixedDate'], 'errors.required');
    if (v.serviceLevels.includes('FIXED_TIME') && !/^([01]\d|2[0-3]):[0-5]\d$/.test(v.fixedTime))
      add(['fixedTime'], 'errors.required');
    if (v.adr && !/^\s*\d{4}(\s*,\s*\d{4})*\s*$/.test(v.unNumbers))
      add(['unNumbers'], 'errors.unNumbers');
    if (v.insurance && !(typeof v.goodsValue === 'number' && v.goodsValue > 0))
      add(['goodsValue'], 'errors.positive');
    if (!v.termsAccepted) add(['termsAccepted'], 'errors.required');
  });

export type FormValues = z.infer<typeof formSchema>;
export type LineValues = z.infer<typeof lineSchema>;

/** Fields checked before leaving each step ("Weiter"). */
export const STEP_FIELDS: Record<StepKey, string[]> = {
  who: ['customerReference', 'guest'],
  route: ['pickup', 'delivery'],
  goods: ['lines'],
  service: ['serviceLevels', 'fixedDate', 'fixedTime', 'unNumbers', 'goodsValue'],
  review: ['termsAccepted'],
};

/** A new line: one Euro pallet, not stackable. Length and width are filled from the
 *  packaging type the API lists; quantity, height and weight are left for the customer. */
export const emptyLine = (): LineValues => ({
  quantity: '',
  packaging: 'EUP',
  length: '',
  width: '',
  height: '',
  weightMode: 'TOTAL',
  weight: '',
  stackable: false,
  description: '',
});

export const defaultValues = (isGuest: boolean): FormValues => ({
  isGuest,
  customerReference: '',
  guest: { company: '', name: '', email: '', phone: '' },
  pickup: { plz: '', city: '', company: '', street: '', date: '', timeWindow: '' },
  delivery: { plz: '', city: '', company: '', street: '', date: '', deadline: '' },
  lines: [emptyLine()],
  // compare Standard, Express and Fixtermin (Tag) by default (decision 111)
  serviceLevels: ['STANDARD', 'EXPRESS', 'FIXED_DAY'],
  fixedDate: '',
  fixedTime: '',
  extras: {
    tail_lift_pickup: false,
    tail_lift_delivery: false,
    avis: false,
    pallet_exchange: false,
  },
  dedicatedTruck: false,
  temperatureControlled: false,
  adr: false,
  unNumbers: '',
  goodsValue: '',
  insurance: false,
  notes: '',
  termsAccepted: false,
});

const text = (v: string) => (v.trim() === '' ? undefined : v.trim());
const num = (v: number | '') => (v === '' ? undefined : v);

/** Form values -> request body (contract 1.7). Empty sizes are left out: the API fills
 *  them from the packaging type and lists them as defaults_applied. */
export function toBody(
  v: FormValues,
  requestId: string,
  replacesQuoteNo: string | null,
): QuoteRequestBody {
  const levels = v.serviceLevels.length ? v.serviceLevels : ['STANDARD'];
  const fixed = levels.includes('FIXED_DAY') || levels.includes('FIXED_TIME');
  const body: QuoteRequestBody = {
    schema_version: '1.7',
    request_id: requestId,
    customer_reference: text(v.customerReference) ?? null,
    pickup: {
      plz: v.pickup.plz,
      city: text(v.pickup.city) ?? null,
      company: text(v.pickup.company) ?? null,
      street: text(v.pickup.street) ?? null,
      country: 'DE',
      date: v.pickup.date,
      time_window: text(v.pickup.timeWindow) ?? null,
    },
    delivery: {
      plz: v.delivery.plz,
      city: text(v.delivery.city) ?? null,
      company: text(v.delivery.company) ?? null,
      street: text(v.delivery.street) ?? null,
      country: 'DE',
      date: isIsoDay(v.delivery.date) ? v.delivery.date : null,
      deadline: isIsoDay(v.delivery.deadline) ? v.delivery.deadline : null,
    },
    service_levels: levels as QuoteRequestBody['service_levels'],
    fixed_date: fixed && isIsoDay(v.fixedDate) ? v.fixedDate : null,
    fixed_time: levels.includes('FIXED_TIME') ? (text(v.fixedTime) ?? null) : null,
    extras: { ...v.extras },
    dedicated_truck: v.dedicatedTruck,
    temperature_controlled: v.temperatureControlled,
    adr: v.adr
      ? {
          un_numbers: v.unNumbers
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
        }
      : null,
    goods_value_eur: v.goodsValue === '' ? null : String(v.goodsValue),
    insurance_requested: v.insurance,
    notes: text(v.notes) ?? null,
    terms_accepted: v.termsAccepted,
    lines: v.lines.map(toLine),
  };
  if (v.isGuest) {
    body.guest = {
      company: text(v.guest.company) ?? null,
      name: text(v.guest.name) ?? null,
      email: text(v.guest.email) ?? null,
      phone: text(v.guest.phone) ?? null,
    };
  }
  if (replacesQuoteNo) body.replaces_quote_no = replacesQuoteNo;
  return body;
}

/** One goods line of the form -> the API's goods line (request body and measures preview). */
export function toLine(l: LineValues): GoodsLine {
  return {
    quantity: Number(l.quantity),
    packaging: l.packaging,
    description: text(l.description) ?? null,
    length_cm: num(l.length) === undefined ? null : String(l.length),
    width_cm: num(l.width) === undefined ? null : String(l.width),
    height_cm: num(l.height) === undefined ? null : String(l.height),
    weight_per_unit_kg: l.weightMode === 'PER_UNIT' && l.weight !== '' ? String(l.weight) : null,
    total_weight_kg: l.weightMode === 'TOTAL' && l.weight !== '' ? String(l.weight) : null,
    stackable: l.stackable,
  };
}

/** Postcodes, places and day from the home page's quick start
 *  (?pickup=&pickupCity=&delivery=&deliveryCity=&date=; a missing place is looked up). */
export function withQuickStart(values: FormValues, params: URLSearchParams): FormValues {
  const plz = (v: string | null) => (v && /^\d{5}$/.test(v) ? v : null);
  const pickup = plz(params.get('pickup'));
  const delivery = plz(params.get('delivery'));
  const date = params.get('date');
  if (!pickup && !delivery && !date) return values;
  return {
    ...values,
    pickup: {
      ...values.pickup,
      ...(pickup && pickup !== values.pickup.plz
        ? { plz: pickup, city: params.get('pickupCity') ?? '' }
        : {}),
      ...(date && isIsoDay(date) ? { date } : {}),
    },
    delivery: {
      ...values.delivery,
      ...(delivery && delivery !== values.delivery.plz
        ? { plz: delivery, city: params.get('deliveryCity') ?? '' }
        : {}),
    },
  };
}

const toNum = (v: string | number | null | undefined): number | '' =>
  v === null || v === undefined || v === '' ? '' : Number(v);

/** A stored request (GET /quotes/{no}/request) -> form values for "change request". */
export function fromBody(b: QuoteRequestBody): FormValues {
  const base = defaultValues(false);
  return {
    ...base,
    customerReference: b.customer_reference ?? '',
    pickup: {
      plz: b.pickup.plz,
      city: b.pickup.city ?? '',
      company: b.pickup.company ?? '',
      street: b.pickup.street ?? '',
      date: b.pickup.date,
      timeWindow: b.pickup.time_window ?? '',
    },
    delivery: {
      plz: b.delivery.plz,
      city: b.delivery.city ?? '',
      company: b.delivery.company ?? '',
      street: b.delivery.street ?? '',
      date: b.delivery.date ?? '',
      deadline: b.delivery.deadline ?? '',
    },
    lines: (b.lines ?? []).map((l) => ({
      quantity: l.quantity,
      packaging: l.packaging,
      length: toNum(l.length_cm),
      width: toNum(l.width_cm),
      height: toNum(l.height_cm),
      weightMode: l.weight_per_unit_kg ? 'PER_UNIT' : 'TOTAL',
      weight: toNum(l.weight_per_unit_kg ?? l.total_weight_kg),
      stackable: !!l.stackable,
      description: l.description ?? '',
    })),
    serviceLevels: offeredLevels(b.service_levels ?? ['STANDARD'], (c) => c),
    fixedDate: b.fixed_date ?? '',
    fixedTime: b.fixed_time ?? '',
    extras: { ...base.extras, ...(b.extras ?? {}) },
    dedicatedTruck: !!b.dedicated_truck,
    temperatureControlled: !!b.temperature_controlled,
    adr: !!b.adr,
    unNumbers: (b.adr?.un_numbers ?? []).join(', '),
    goodsValue: toNum(b.goods_value_eur),
    insurance: !!b.insurance_requested,
    notes: b.notes ?? '',
  };
}
