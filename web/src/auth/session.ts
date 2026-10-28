// Who is logged in - development version (decision 109). Phase 11 replaces this folder
// with the Keycloak login; nothing outside src/auth knows how the login works.
// Development: the chosen user id is sent as X-Dev-User (the API accepts it only with
// APP_ENV=dev); a guest sends X-Dev-Captcha: passed once the dev captcha is ticked.

export type Role = 'CUSTOMER' | 'ANALYST' | 'ADMIN' | 'GUEST';

export interface DevUser {
  id: string; // user id in app.web_user, or "guest"
  role: Role;
  label: string;
}

export const DEV_USERS: DevUser[] = [
  { id: 'dev-customer-4711', role: 'CUSTOMER', label: 'Kunde 4711' },
  { id: 'dev-customer-2250', role: 'CUSTOMER', label: 'Kunde 2250' },
  { id: 'dev-customer-blocked', role: 'CUSTOMER', label: 'Gesperrter Kunde' },
  { id: 'dev-analyst', role: 'ANALYST', label: 'Analyst' },
  { id: 'dev-admin', role: 'ADMIN', label: 'Admin' },
  { id: 'guest', role: 'GUEST', label: 'Gast' },
];

const KEY = 'freight.devUser';
export const isDevAuth = (import.meta.env.VITE_APP_ENV ?? 'dev') === 'dev';

let current: DevUser = DEV_USERS[0] as DevUser;
let captchaSolved = false;

function load(): void {
  try {
    const id = window.localStorage.getItem(KEY);
    const found = DEV_USERS.find((u) => u.id === id);
    if (found) current = found;
  } catch {
    // storage blocked (private mode): stay with the default user
  }
}
load();

export function currentUser(): DevUser {
  return current;
}

export function setCurrentUser(id: string): DevUser {
  current = DEV_USERS.find((u) => u.id === id) ?? current;
  captchaSolved = false;
  try {
    window.localStorage.setItem(KEY, current.id);
  } catch {
    // ignore: only a convenience
  }
  return current;
}

export function setCaptchaSolved(value: boolean): void {
  captchaSolved = value;
}

export function authHeaders(): Record<string, string> {
  if (!isDevAuth) return {};
  if (current.role === 'GUEST') return captchaSolved ? { 'X-Dev-Captcha': 'passed' } : {};
  return { 'X-Dev-User': current.id };
}
