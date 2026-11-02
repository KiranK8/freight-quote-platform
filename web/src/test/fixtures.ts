// Test data in the shape of the API's answers (contract 1.7). Amounts as the API sends
// them for the worked example (customer 4711, 4 Euro pallets Hamburg -> Munich).
import type { FormOptions, Me, PickupDates, PostcodeInfo, QuoteDetail } from '../api/types';

export const formOptions: FormOptions = {
  schema_version: '1.7',
  today: '2026-11-02',
  earliest_pickup_date: '2026-11-03',
  latest_pickup_date: '2027-01-31',
  service_levels: [
    { code: 'STANDARD', name_de: 'Standard', name_en: 'Standard', transit_days: 2 },
    { code: 'EXPRESS', name_de: 'Express', name_en: 'Express', transit_days: 1 },
    {
      code: 'FIXED_DAY',
      name_de: 'Fixtermin (Tag)',
      name_en: 'Fixed delivery day',
      transit_days: 2,
    },
    {
      code: 'FIXED_TIME',
      name_de: 'Fixtermin (Uhrzeit)',
      name_en: 'Fixed delivery time',
      transit_days: 2,
    },
  ],
  packaging: [
    {
      code: 'EUP',
      name_de: 'Euro-Palette',
      name_en: 'Euro pallet',
      length_cm: '120.0',
      width_cm: '80.0',
      max_height_cm: '220.0',
      default_stackable: false,
      dimensions_required: false,
    },
    {
      code: 'CARTON',
      name_de: 'Karton',
      name_en: 'Carton',
      length_cm: null,
      width_cm: null,
      max_height_cm: null,
      default_stackable: true,
      dimensions_required: true,
    },
  ],
  extras: [
    { code: 'AVIS', name_de: 'Avisierung', name_en: 'Delivery notification' },
    {
      code: 'TAIL_LIFT_DELIVERY',
      name_de: 'Hebebühne Zustellung',
      name_en: 'Tail lift at delivery',
    },
  ],
  decline_reasons: [
    { code: 'PRICE', name_de: 'Preis', name_en: 'Price' },
    { code: 'OTHER', name_de: 'Sonstiges', name_en: 'Other' },
  ],
  service_types: [
    { service_type: 'GROUPAGE', max_chargeable_kg: '3000.000', max_ldm: '6.000', priority: 1 },
    { service_type: 'PART_LOAD', max_chargeable_kg: '15000.000', max_ldm: '11.000', priority: 2 },
    { service_type: 'FTL', max_chargeable_kg: '24000.000', max_ldm: '13.600', priority: 3 },
  ],
  quote_validity_days: 14,
  review_target_hours: '4',
};

export const pickupDates: PickupDates = {
  schema_version: '1.7',
  today: '2026-11-02',
  plz: '20457',
  state: 'Hamburg',
  earliest: '2026-11-03',
  latest: '2027-01-31',
  dates: ['2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06', '2026-11-09', '2026-11-10'],
};

export const postcode = (plz: string): PostcodeInfo => ({
  plz,
  city: plz === '80331' ? 'München' : 'Hamburg',
  state: plz === '80331' ? 'Bayern' : 'Hamburg',
  location_accuracy: 'EXACT',
  places: plz === '80331' ? ['München'] : ['Hamburg'],
});

export const me4711: Me = {
  schema_version: '1.7',
  user_id: 'dev-customer-4711',
  name: 'Lena Brandt',
  role: 'CUSTOMER',
  customer_id: '4711',
  customer_name: 'Testkunde Nord GmbH',
  email: 'einkauf.4711@kunde.example',
  status: 'ACTIVE',
};

const lines = [
  {
    charge_code: 'BASE_FREIGHT',
    description: 'Base freight (zone 7, 2000-2500 kg)',
    basis: 'PER_100KG',
    rate: '15.8000',
    quantity: '24.000',
    unit: '100 kg',
    amount: '379.20',
    vat_rate: '19.00',
  },
  {
    charge_code: 'DISCOUNT',
    description: 'Discount 8 % (contract)',
    basis: 'PERCENT',
    rate: '8.0000',
    quantity: '379.200',
    unit: 'EUR',
    amount: '-30.34',
    vat_rate: '19.00',
  },
];

export function quote(changes: Partial<QuoteDetail> = {}): QuoteDetail {
  return {
    schema_version: '1.7',
    quote_number: 'Q-2026-000905',
    version: 1,
    status: 'SHOWN',
    service_level: 'STANDARD',
    request_id: '81d01414-2941-40dd-88ae-e59d67719578',
    customer_reference: 'PO-2026-118',
    guest_request_link: null,
    price_date: '2026-11-10',
    issue_date: '2026-11-02',
    valid_until: '2026-11-10',
    pickup_plz: '20457',
    pickup_city: 'Hamburg',
    pickup_date: '2026-11-10',
    delivery_plz: '80331',
    delivery_city: 'München',
    chargeable_weight_kg: '2400.000',
    lines,
    net_eur: '498.12',
    vat_eur: '94.64',
    gross_eur: '592.76',
    allowed_actions: ['ACCEPT', 'DECLINE'],
    other_options: [],
    messages: [
      {
        code: 'PRICE_SHOWN',
        message_de: 'Ihr Preis ist sofort gültig.',
        message_en: 'Your price is valid now.',
      },
    ],
    goods: [
      {
        quantity: 4,
        packaging: 'EUP',
        description: 'Maschinenteile',
        length_cm: '120.0',
        width_cm: '80.0',
        height_cm: '150.0',
        total_weight_kg: '1450.000',
        stackable: false,
      },
    ],
    chargeable_weight: {
      actual_kg: '1450',
      volume_m3: '5.760',
      volume_weight_kg: '1440',
      ldm: '1.60',
      ldm_weight_kg: '2400',
      chargeable_kg: '2400',
      basis: 'LDM',
      explanation: {
        code: 'CHARGEABLE_WEIGHT',
        message_de: 'Frachtpflichtiges Gewicht 2.400 kg',
        message_en: 'Chargeable weight 2,400 kg',
      },
    },
    defaults_applied: [],
    warnings: [],
    ...changes,
  };
}
