// Login with Keycloak (decision 118) - the only file that knows keycloak-js.
// - check-sso: on start a hidden frame (silent-check-sso.html) asks Keycloak whether the
//   browser is still logged in; nobody is sent to a login page without clicking
// - authorization code flow with PKCE (S256); the tokens stay in memory (never in
//   localStorage or cookies of this site)
// - the 5-minute access token is refreshed shortly before it expires; if that fails (the
//   session ended), the user logs in again and comes back to the same page - the request
//   form keeps its draft (route, goods, services) in the meantime
import Keycloak from 'keycloak-js';
import { SessionExpired, type LoginAdapter } from './adapter';

const url = import.meta.env.VITE_KEYCLOAK_URL || `${window.location.origin}/auth`;
const kc = new Keycloak({ url, realm: 'freight', clientId: 'web' });

let refreshing: Promise<boolean> | null = null;

function refresh(minValidity: number): Promise<boolean> {
  // one refresh at a time, even when several calls ask together
  refreshing ??= kc.updateToken(minValidity).finally(() => {
    refreshing = null;
  });
  return refreshing;
}

export const keycloakAdapter: LoginAdapter = {
  async init() {
    kc.onTokenExpired = () => {
      refresh(30).catch(() => keycloakAdapter.reLogin());
    };
    return kc.init({
      onLoad: 'check-sso',
      pkceMethod: 'S256',
      silentCheckSsoRedirectUri: `${window.location.origin}/silent-check-sso.html`,
      checkLoginIframe: false,
      responseMode: 'fragment',
    });
  },
  async token() {
    if (!kc.authenticated) return null;
    try {
      await refresh(30);
    } catch {
      keycloakAdapter.reLogin();
      throw new SessionExpired();
    }
    return kc.token ?? null;
  },
  login() {
    void kc.login({ redirectUri: window.location.href });
  },
  register() {
    void kc.register({ redirectUri: window.location.href });
  },
  logout() {
    void kc.logout({ redirectUri: `${window.location.origin}/` });
  },
  reLogin() {
    void kc.login({ redirectUri: window.location.href });
  },
  roles() {
    return kc.realmAccess?.roles ?? [];
  },
};
