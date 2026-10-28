// Who is logged in (decision 118). Nothing outside src/auth knows how the login works:
// the API client asks authHeaders() for the Authorization header, pages ask useAuth().
import type { LoginAdapter } from './adapter';
import { keycloakAdapter } from './keycloak';

export type Role = 'CUSTOMER' | 'ANALYST' | 'ADMIN' | 'GUEST';

let adapter: LoginAdapter = keycloakAdapter;
let loggedIn = false;

/** component tests replace the login system with a fake */
export function setLoginAdapter(next: LoginAdapter): void {
  adapter = next;
}

export function loginAdapter(): LoginAdapter {
  return adapter;
}

const START_TIMEOUT_MS = 15_000;

/** Check for an existing login. If the login server does not answer in time, the site
 *  goes on for guests (it must never hang on "loading"). */
export async function startLogin(): Promise<boolean> {
  const timeout = new Promise<boolean>((resolve) =>
    setTimeout(() => resolve(false), START_TIMEOUT_MS),
  );
  loggedIn = await Promise.race([adapter.init(), timeout]);
  return loggedIn;
}

export function isLoggedIn(): boolean {
  return loggedIn;
}

export async function authHeaders(): Promise<Record<string, string>> {
  if (!loggedIn) return {};
  const token = await adapter.token();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** the API refused the token (expired, revoked): log in again, back to this page */
export function sessionEnded(): void {
  if (loggedIn) adapter.reLogin();
}
