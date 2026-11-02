// MSW: prepared API answers for component tests (no server needed). Tests can replace
// single answers with server.use(...).
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { formOptions, me4711, pickupDates, postcode } from './fixtures';

export const api = (path: string) => `${window.location.origin}/api${path}`;

export const handlers = [
  http.get(api('/v1/reference/company'), () =>
    HttpResponse.json({
      schema_version: '1.7',
      name: 'Testfirma Spedition',
      street: 'Teststraße 1',
      plz: '10115',
      city: 'Berlin',
      country: 'DE',
      phone: null,
      email: 'info@firma.example',
      website: null,
      vat_id: null,
      register_court: null,
      register_no: null,
      managing_director: null,
    }),
  ),
  http.get(api('/v1/reference/form-options'), () => HttpResponse.json(formOptions)),
  http.get(api('/v1/reference/pickup-dates'), () => HttpResponse.json(pickupDates)),
  http.get(api('/v1/reference/terms'), () =>
    HttpResponse.json({
      schema_version: '1.7',
      language: 'de',
      terms: [{ no: 1, text: 'Alle Preise netto.' }],
    }),
  ),
  http.get(api('/v1/postcodes/:plz'), ({ params }) =>
    params.plz === '00001'
      ? HttpResponse.json(
          {
            schema_version: '1.7',
            request_id: null,
            error_id: null,
            errors: [
              {
                field: 'path.plz',
                code: 'POSTCODE_UNKNOWN',
                message_de: 'Unbekannt',
                message_en: 'Unknown',
              },
            ],
          },
          { status: 404 },
        )
      : HttpResponse.json(postcode(String(params.plz))),
  ),
  http.get(api('/v1/me'), () => HttpResponse.json(me4711)),
];

export const server = setupServer(...handlers);
