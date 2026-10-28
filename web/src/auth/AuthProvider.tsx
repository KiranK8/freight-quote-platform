import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError, apiGet } from '../api/client';
import type { Me } from '../api/types';
import { Loading } from '../components/Loading';
import { clearDraft } from '../features/request/draft';
import { AuthContext, type AuthState } from './context';
import { loginAdapter, type Role, startLogin } from './session';

function tokenRole(roles: string[]): Role {
  if (roles.includes('admin')) return 'ADMIN';
  if (roles.includes('analyst')) return 'ANALYST';
  return roles.includes('customer') ? 'CUSTOMER' : 'GUEST';
}

/** Checks the login once at start (no login page unless the user clicks "Anmelden"), then
 *  asks the API who this is: role and status come from the API's account, not the token. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<{ ready: boolean; me: Me | null; fallback: Role }>({
    ready: false,
    me: null,
    fallback: 'GUEST',
  });

  useEffect(() => {
    let active = true;
    const done = (me: Me | null, fallback: Role = 'GUEST') =>
      active && setState({ ready: true, me, fallback });
    startLogin()
      .then(async (loggedIn) => {
        if (!loggedIn) return done(null);
        try {
          done(await apiGet<Me>('/v1/me'));
        } catch (error) {
          // API not reachable: navigation from the token's roles (the pages show the
          // "not reachable" banner, the API checks everything again); refused (403
          // blocked): treated like a guest
          const down = error instanceof ApiError && (error.status === 0 || error.status >= 500);
          done(null, down ? tokenRole(loginAdapter().roles()) : 'GUEST');
        }
      })
      .catch(() => done(null)); // login server unreachable: the site works for guests
    return () => {
      active = false;
    };
  }, []);

  const value = useMemo<AuthState>(() => {
    const adapter = loginAdapter();
    const me = state.me;
    return {
      role: me ? me.role : state.fallback,
      me,
      pending: me?.status === 'PENDING',
      login: () => adapter.login(),
      register: () => adapter.register(),
      logout: () => {
        // another person may use this browser next: nothing may stay behind
        queryClient.clear();
        clearDraft();
        adapter.logout();
      },
    };
  }, [state.me, state.fallback, queryClient]);

  if (!state.ready) return <Loading />;
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
