import { MantineProvider } from '@mantine/core';
import { DatesProvider } from '@mantine/dates';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { AuthProvider } from '../auth/AuthProvider';

/** Render with every provider the pages need; `path` is the route pattern. Resolves once
 *  the (fake) login has been checked and the page is shown. */
export async function renderPage(
  ui: ReactElement,
  { route = '/', path = '*', client }: { route?: string; path?: string; client?: QueryClient } = {},
) {
  const queryClient =
    client ??
    new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const result = {
    queryClient,
    ...render(
      <MantineProvider>
        <DatesProvider settings={{ locale: 'de' }}>
          <QueryClientProvider client={queryClient}>
            <AuthProvider>
              <MemoryRouter initialEntries={[route]}>
                <Routes>
                  <Route
                    path={path}
                    element={
                      <>
                        <span data-testid="auth-ready" hidden />
                        {ui}
                      </>
                    }
                  />
                </Routes>
              </MemoryRouter>
            </AuthProvider>
          </QueryClientProvider>
        </DatesProvider>
      </MantineProvider>,
    ),
  };
  await screen.findByTestId('auth-ready');
  return result;
}
