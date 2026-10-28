import { describe, expect, it } from 'vitest';
import { mapApiField } from './fieldMap';
import { defaultValues, formSchema, fromBody, toBody, type FormValues } from './model';

const example = (): FormValues => ({
  ...defaultValues(false),
  pickup: {
    plz: '20457',
    city: 'Hamburg',
    company: '',
    street: '',
    date: '2026-11-10',
    timeWindow: '',
  },
  delivery: { plz: '80331', city: 'München', company: '', street: '', date: '', deadline: '' },
  lines: [
    {
      quantity: 4,
      packaging: 'EUP',
      length: 120,
      width: 80,
      height: 150,
      weightMode: 'TOTAL',
      weight: 1450,
      stackable: false,
      description: 'Maschinenteile',
    },
  ],
  fixedDate: '2026-11-12',
  extras: { tail_lift_pickup: false, tail_lift_delivery: true, avis: true, pallet_exchange: true },
  goodsValue: 18000,
  insurance: true,
  termsAccepted: true,
});

describe('form values <-> request body', () => {
  it('builds the body of the worked example (REQ-0002) without any price', () => {
    const body = toBody(example(), 'req-1', null);
    expect(body.service_levels).toEqual(['STANDARD', 'EXPRESS', 'FIXED_DAY']);
    expect(body.fixed_date).toBe('2026-11-12');
    expect(body.lines?.[0]).toMatchObject({
      quantity: 4,
      packaging: 'EUP',
      total_weight_kg: '1450',
      height_cm: '150',
    });
    expect(body.goods_value_eur).toBe('18000');
    expect(JSON.stringify(body)).not.toMatch(/gross|net_eur|vat|chargeable/);
  });

  it('leaves empty sizes out (the API takes them from the packaging)', () => {
    const v = example();
    v.lines[0] = { ...v.lines[0]!, length: '', width: '', height: '' };
    const line = toBody(v, 'x', null).lines?.[0];
    expect([line?.length_cm, line?.width_cm, line?.height_cm]).toEqual([null, null, null]);
  });

  it('sends replaces_quote_no for a changed request and reads a stored request back', () => {
    const body = toBody(example(), 'req-2', 'Q-2026-000905');
    expect(body.replaces_quote_no).toBe('Q-2026-000905');
    const again = fromBody(body);
    expect(again.pickup.date).toBe('2026-11-10');
    expect(again.lines[0]?.weight).toBe(1450);
    expect(again.termsAccepted).toBe(false);
  });

  it('validates per rule (guest e-mail, fixed date, UN numbers, terms)', () => {
    const v = {
      ...example(),
      isGuest: true,
      fixedDate: '',
      adr: true,
      unNumbers: '12',
      termsAccepted: false,
    };
    const result = formSchema.safeParse(v);
    expect(result.success).toBe(false);
    const paths = result.error?.issues.map((i) => i.path.join('.'));
    expect(paths).toEqual(
      expect.arrayContaining(['guest.email', 'fixedDate', 'unNumbers', 'termsAccepted']),
    );
  });
});

describe('API error fields land on the right step and field', () => {
  it.each([
    ['pickup.date', 'pickup.date', 'route'],
    ['delivery.plz', 'delivery.plz', 'route'],
    ['lines[0].height_cm', 'lines.0.height', 'goods'],
    ['lines', 'lines', 'goods'],
    ['guest.email', 'guest.email', 'who'],
    ['adr.un_numbers', 'unNumbers', 'service'],
    ['terms_accepted', 'termsAccepted', 'review'],
  ])('%s -> %s on step %s', (api, name, step) => {
    expect(mapApiField(api)).toEqual({ name, step });
  });

  it('a request-wide error goes to the summary only', () => {
    expect(mapApiField(null)).toEqual({ name: null, step: 'review' });
    expect(mapApiField('customer_no')).toEqual({ name: null, step: 'review' });
  });
});
