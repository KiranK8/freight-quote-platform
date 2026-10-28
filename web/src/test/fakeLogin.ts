// A fake login system for component tests (the real one is Keycloak, src/auth/keycloak.ts).
// By default the tests are logged in as customer 4711 (MSW answers /v1/me with me4711).
import type { LoginAdapter } from '../auth/adapter';

export const fakeLogin = {
  loggedIn: true,
  calls: [] as string[],
  reset() {
    this.loggedIn = true;
    this.calls = [];
  },
};

export const fakeAdapter: LoginAdapter = {
  init: async () => fakeLogin.loggedIn,
  token: async () => (fakeLogin.loggedIn ? 'test-token' : null),
  login: () => void fakeLogin.calls.push('login'),
  register: () => void fakeLogin.calls.push('register'),
  logout: () => void fakeLogin.calls.push('logout'),
  reLogin: () => void fakeLogin.calls.push('reLogin'),
  roles: () => (fakeLogin.loggedIn ? ['customer'] : []),
};
