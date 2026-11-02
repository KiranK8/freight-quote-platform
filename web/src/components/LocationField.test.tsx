import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import type { LocationOption } from '../api/types';
import { renderPage } from '../test/render';
import { api, server } from '../test/server';
import { type Location, LocationField } from './LocationField';

const munich: LocationOption = {
  plz: '80335',
  city: 'München',
  place: null,
  state: 'Bayern',
  label: '80335 München',
  matched_by: 'EXONYM',
  exonym: 'Munich',
  postcode_count: 75,
};

function answer(q: string) {
  const results = q.toLowerCase().startsWith('mun') ? [munich] : [];
  return HttpResponse.json({
    schema_version: '1.7',
    query: q,
    results,
    total: results.length,
    outside_germany: q === 'Wien',
  });
}

function Harness() {
  const [value, setValue] = useState<Location | null>(null);
  return (
    <>
      <LocationField label="Postleitzahl oder Ort" value={value} onChange={setValue} testId="t" />
      <output data-testid="value">{value ? `${value.plz}|${value.city}` : 'none'}</output>
    </>
  );
}

describe('location field', () => {
  it('suggests after two characters and fills postcode and place with the keyboard', async () => {
    server.use(
      http.get(api('/v1/locations/search'), ({ request }) =>
        answer(new URL(request.url).searchParams.get('q') ?? ''),
      ),
    );
    const user = userEvent.setup();
    await renderPage(<Harness />);
    const input = screen.getByRole('combobox', { name: /Postleitzahl oder Ort/ });
    await user.type(input, 'munich');
    expect(await screen.findByText('80335 München (Munich)')).toBeInTheDocument();
    expect(screen.getByText(/Alle 75 Postleitzahlen/)).toBeInTheDocument();
    await user.keyboard('{Enter}');
    await waitFor(() => expect(screen.getByTestId('value')).toHaveTextContent('80335|München'));
    expect(input).toHaveValue('80335 München');
    // typing again clears the choice but keeps the typed text
    await user.clear(input);
    await user.type(input, 'Wien');
    expect(input).toHaveValue('Wien');
    expect(screen.getByTestId('value')).toHaveTextContent('none');
    expect(await screen.findByText(/Nur Adressen in Deutschland/)).toBeInTheDocument();
  });

  it('says "only addresses in Germany" when nothing matches', async () => {
    server.use(
      http.get(api('/v1/locations/search'), ({ request }) =>
        answer(new URL(request.url).searchParams.get('q') ?? ''),
      ),
    );
    const user = userEvent.setup();
    await renderPage(<Harness />);
    await user.type(screen.getByRole('combobox'), 'Wien');
    expect(await screen.findByText(/Nur Adressen in Deutschland/)).toBeInTheDocument();
    expect(screen.getByTestId('value')).toHaveTextContent('none');
  });
});
