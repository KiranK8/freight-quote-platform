import { QueryClient } from '@tanstack/react-query';
import { act, render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from './AuthProvider';
import { useAuth } from './context';
import { authHeaders } from './session';

function Probe({ onReady }: { onReady: (s: ReturnType<typeof useAuth>) => void }) {
  onReady(useAuth());
  return null;
}

describe('dev user switch', () => {
  it('clears the cached data and the draft, and changes the login header', () => {
    const client = new QueryClient();
    client.setQueryData(['quote', 'Q-2026-000905'], { gross_eur: '592.76' });
    window.localStorage.setItem('freight.requestDraft', '{"lines":[]}');
    let state: ReturnType<typeof useAuth> | null = null;
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <Probe onReady={(s) => (state = s)} />
        </AuthProvider>
      </QueryClientProvider>,
    );
    act(() => state!.switchUser('dev-customer-2250'));
    expect(client.getQueryData(['quote', 'Q-2026-000905'])).toBeUndefined();
    expect(window.localStorage.getItem('freight.requestDraft')).toBeNull();
    expect(authHeaders()).toEqual({ 'X-Dev-User': 'dev-customer-2250' });
    act(() => state!.switchUser('guest'));
    expect(authHeaders()).toEqual({});
  });
});
