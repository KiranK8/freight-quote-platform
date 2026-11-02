import { MantineProvider } from '@mantine/core';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { me4711 } from '../test/fixtures';
import { fakeLogin } from '../test/fakeLogin';
import { api, server } from '../test/server';
import { AuthProvider } from './AuthProvider';
import { useAuth } from './context';
import { authHeaders } from './session';

function Probe() {
  const { ready, role, pending, logout } = useAuth();
  if (!ready) return <p>checking</p>;
  return (
    <button type="button" onClick={logout}>
      {role}
      {pending ? ' pending' : ''}
    </button>
  );
}

function renderAuth(client = new QueryClient()) {
  render(
    <MantineProvider>
      <QueryClientProvider client={client}>
        <AuthProvider>
          <Probe />
        </AuthProvider>
      </QueryClientProvider>
    </MantineProvider>,
  );
  return client;
}

describe('login', () => {
  it('takes role and status from the API account and sends the token', async () => {
    renderAuth();
    expect(await screen.findByRole('button')).toHaveTextContent('CUSTOMER');
    expect(await authHeaders()).toEqual({ Authorization: 'Bearer test-token' });
  });

  it('is a guest without login (no header)', async () => {
    fakeLogin.loggedIn = false;
    renderAuth();
    expect(await screen.findByRole('button')).toHaveTextContent('GUEST');
    expect(await authHeaders()).toEqual({});
  });

  it('renders public content at once, as a guest, while the login is checked', () => {
    renderAuth();
    expect(screen.getByText('checking')).toBeInTheDocument();
  });

  it('shows a pending account', async () => {
    server.use(http.get(api('/v1/me'), () => HttpResponse.json({ ...me4711, status: 'PENDING' })));
    renderAuth();
    expect(await screen.findByRole('button')).toHaveTextContent('CUSTOMER pending');
  });

  it('logout clears cached data and the draft', async () => {
    const client = new QueryClient();
    client.setQueryData(['quote', 'Q-2026-000905'], { gross_eur: '592.76' });
    window.localStorage.setItem('freight.requestDraft', '{"lines":[]}');
    renderAuth(client);
    (await screen.findByRole('button')).click();
    await waitFor(() => expect(fakeLogin.calls).toContain('logout'));
    expect(client.getQueryData(['quote', 'Q-2026-000905'])).toBeUndefined();
    expect(window.localStorage.getItem('freight.requestDraft')).toBeNull();
  });

  it('starts a new login when the API refuses the token', async () => {
    server.use(
      http.get(api('/v1/quotes'), () =>
        HttpResponse.json(
          {
            schema_version: '1.7',
            request_id: null,
            error_id: null,
            errors: [{ field: null, code: 'TOKEN_EXPIRED', message_de: '', message_en: '' }],
          },
          { status: 401 },
        ),
      ),
    );
    renderAuth();
    await screen.findByRole('button');
    const { apiGet } = await import('../api/client');
    await expect(apiGet('/v1/quotes')).rejects.toThrow();
    expect(fakeLogin.calls).toContain('reLogin');
  });
});
