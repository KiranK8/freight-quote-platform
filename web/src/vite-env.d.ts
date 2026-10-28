/// <reference types="vite/client" />
interface ImportMetaEnv {
  /** "dev": development login (user switcher). Phase 11: "prod" with Keycloak. */
  readonly VITE_APP_ENV?: string;
}
interface ImportMeta {
  readonly env: ImportMetaEnv;
}
