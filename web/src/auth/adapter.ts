// What the website needs from a login system (decision 118). The Keycloak implementation
// is in keycloak.ts; component tests use a fake (src/test/setup.ts).
export interface LoginAdapter {
  /** check for an existing login without showing a page; true = logged in */
  init(): Promise<boolean>;
  /** a valid access token (refreshed when it expires within 30 s), or null for guests */
  token(): Promise<string | null>;
  login(): void;
  register(): void;
  logout(): void;
  /** the session ended: log in again and come back to the current page */
  reLogin(): void;
  /** realm roles of the token (only used while the API cannot be reached) */
  roles(): string[];
}

export class SessionExpired extends Error {
  constructor() {
    super('SESSION_EXPIRED');
  }
}
