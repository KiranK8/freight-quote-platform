// Draft of the request form in localStorage (decision 111): route, goods and services,
// never contact data (guest name, e-mail, phone, companies, streets). Every access is
// wrapped in try/catch - storage can be full or blocked (private mode).
import type { FormValues } from './model';

const KEY = 'freight.requestDraft';

type Draft = Pick<
  FormValues,
  | 'lines'
  | 'serviceLevels'
  | 'fixedDate'
  | 'fixedTime'
  | 'extras'
  | 'dedicatedTruck'
  | 'temperatureControlled'
  | 'adr'
  | 'unNumbers'
  | 'goodsValue'
  | 'insurance'
> & {
  pickup: Pick<FormValues['pickup'], 'plz' | 'city' | 'date' | 'timeWindow'>;
  delivery: Pick<FormValues['delivery'], 'plz' | 'city' | 'date' | 'deadline'>;
};

export function saveDraft(v: FormValues): void {
  const draft: Draft = {
    pickup: {
      plz: v.pickup.plz,
      city: v.pickup.city,
      date: v.pickup.date,
      timeWindow: v.pickup.timeWindow,
    },
    delivery: {
      plz: v.delivery.plz,
      city: v.delivery.city,
      date: v.delivery.date,
      deadline: v.delivery.deadline,
    },
    lines: v.lines,
    serviceLevels: v.serviceLevels,
    fixedDate: v.fixedDate,
    fixedTime: v.fixedTime,
    extras: v.extras,
    dedicatedTruck: v.dedicatedTruck,
    temperatureControlled: v.temperatureControlled,
    adr: v.adr,
    unNumbers: v.unNumbers,
    goodsValue: v.goodsValue,
    insurance: v.insurance,
  };
  try {
    window.localStorage.setItem(KEY, JSON.stringify(draft));
  } catch {
    // storage blocked or full: the draft is only a convenience
  }
}

export function loadDraft(base: FormValues): FormValues {
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return base;
    const d = JSON.parse(raw) as Partial<Draft>;
    return {
      ...base,
      ...d,
      pickup: { ...base.pickup, ...(d.pickup ?? {}) },
      delivery: { ...base.delivery, ...(d.delivery ?? {}) },
      extras: { ...base.extras, ...(d.extras ?? {}) },
      lines: d.lines?.length ? d.lines : base.lines,
    };
  } catch {
    return base;
  }
}

export function clearDraft(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}
