import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { renderPage } from '../../test/render';
import { api, server } from '../../test/server';
import { RequestPage } from './RequestPage';

const draft = {
  pickup: { plz: '20457', city: 'Hamburg', date: '2026-11-10', timeWindow: '' },
  delivery: { plz: '80331', city: 'München', date: '', deadline: '' },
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
  serviceLevels: ['STANDARD'],
  fixedDate: '',
  fixedTime: '',
  extras: { tail_lift_pickup: false, tail_lift_delivery: true, avis: true, pallet_exchange: true },
  dedicatedTruck: false,
  temperatureControlled: false,
  adr: false,
  unNumbers: '',
  goodsValue: '',
  insurance: false,
};

describe('request form', () => {
  it('checks a step before going on and puts the focus on the first error', async () => {
    const user = userEvent.setup();
    await renderPage(<RequestPage />);
    await screen.findByTestId('step-who');
    await user.click(screen.getByTestId('next'));
    await screen.findByTestId('step-route');
    await user.click(screen.getByTestId('next'));
    const plz = screen.getAllByLabelText(/Postleitzahl/)[0]!;
    await waitFor(() => expect(plz).toHaveFocus());
    expect(
      screen.getAllByText(
        'Bitte wählen Sie einen Vorschlag (Postleitzahl oder Ort in Deutschland).',
      ).length,
    ).toBeGreaterThan(0);
    expect(screen.getByTestId('step-route')).toBeInTheDocument();
  });

  it('puts API errors on the right step and field, with a summary on top', async () => {
    window.localStorage.setItem('freight.requestDraft', JSON.stringify(draft));
    let sent: Record<string, unknown> | null = null;
    server.use(
      http.post(api('/v1/quotes'), async ({ request }) => {
        sent = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(
          {
            schema_version: '1.7',
            request_id: sent.request_id,
            error_id: null,
            errors: [
              {
                field: 'pickup.date',
                code: 'PICKUP_NOT_WORKING_DAY',
                message_de: 'Abholung nur an Werktagen (Sonntag).',
                message_en: 'Pickup only on working days (Sunday).',
              },
              {
                field: 'delivery.plz',
                code: 'POSTCODE_UNKNOWN',
                message_de: 'Diese Postleitzahl gibt es in Deutschland nicht.',
                message_en: 'Unknown postcode.',
              },
            ],
          },
          { status: 422, headers: { 'X-Request-ID': 'abc123' } },
        );
      }),
    );
    const user = userEvent.setup();
    await renderPage(<RequestPage />);
    for (const step of ['who', 'route', 'goods', 'service']) {
      await screen.findByTestId(`step-${step}`);
      await user.click(screen.getByTestId('next'));
    }
    await screen.findByTestId('step-review');
    await user.click(screen.getByTestId('terms-accept'));
    await user.click(screen.getByTestId('submit'));
    const summary = await screen.findByTestId('error-summary');
    expect(summary).toHaveFocus();
    expect(within(summary).getByText('Abholung nur an Werktagen (Sonntag).')).toBeInTheDocument();
    // jumped to the step of the first error, the error is at its field
    expect(await screen.findByTestId('step-route')).toBeInTheDocument();
    expect(
      screen.getAllByText('Diese Postleitzahl gibt es in Deutschland nicht.').length,
    ).toBeGreaterThan(1);
    expect(sent).not.toBeNull();
    expect((sent as unknown as { pickup: { date: string } }).pickup.date).toBe('2026-11-10');
  });

  it('keeps no contact data in the draft', async () => {
    await renderPage(<RequestPage />);
    await screen.findByTestId('step-who');
    const saved = window.localStorage.getItem('freight.requestDraft') ?? '';
    expect(saved).not.toMatch(/guest|email|customerReference|company|street/);
  });
});
