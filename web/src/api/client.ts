// The one way the website talks to the API (decision 108).
// - base URL "/api": Vite (dev) and Caddy (Docker) forward it to the quote API
// - the Authorization header comes from src/auth (the only place that knows how we log
//   in); a 401 for an expired or revoked token starts a new login (back to this page)
// - every error becomes an ApiError with status, the API's error items (field, code,
//   German and English text), the X-Request-ID of the call and Retry-After for 429
// - Accept-Language = the page language: the API writes price line texts in it (contract 1.5)
// - network errors and 503 mark the API as unreachable (banner)
import { authHeaders, sessionEnded } from '../auth/session';
import i18n from '../i18n';
import { reportReachable } from './status';
import type { ErrorItem, ErrorResponse } from './types';

export class ApiError extends Error {
  readonly status: number;
  readonly errors: ErrorItem[];
  readonly requestId: string | null;
  readonly retryAfter: number | null;
  readonly errorId: string | null;

  constructor(
    status: number,
    errors: ErrorItem[],
    requestId: string | null,
    retryAfter: number | null = null,
    errorId: string | null = null,
  ) {
    super(errors[0]?.code ?? `HTTP_${status}`);
    this.status = status;
    this.errors = errors;
    this.requestId = requestId;
    this.retryAfter = retryAfter;
    this.errorId = errorId;
  }

  get code(): string {
    return this.errors[0]?.code ?? (this.status === 0 ? 'NETWORK' : `HTTP_${this.status}`);
  }
}

export interface ApiResult<T> {
  data: T;
  status: number;
  replay: boolean;
}

const NETWORK: ErrorItem = {
  field: null,
  code: 'NETWORK',
  message_de: 'Der Dienst ist gerade nicht erreichbar.',
  message_en: 'The service cannot be reached right now.',
};

export async function apiRequest<T>(
  path: string,
  options: { method?: 'GET' | 'POST'; body?: unknown; signal?: AbortSignal } = {},
): Promise<ApiResult<T>> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Accept-Language': i18n.language.startsWith('en') ? 'en' : 'de',
    ...(await authHeaders()),
  };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json; charset=utf-8';
  let response: Response;
  try {
    // full address on the own site ("/api/..."): the same in the browser, and works in tests
    response = await fetch(`${window.location.origin}/api${path}`, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
      credentials: 'omit',
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    reportReachable(false);
    throw new ApiError(0, [NETWORK], null);
  }
  const requestId = response.headers.get('X-Request-ID');
  const text = await response.text();
  let json: unknown;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }
  if (response.ok) {
    reportReachable(true);
    return {
      data: json as T,
      status: response.status,
      replay: response.headers.get('Idempotent-Replay') === 'true',
    };
  }
  // 502/504 come from the proxy when the API container is down
  if ([502, 503, 504].includes(response.status)) reportReachable(false);
  else reportReachable(true);
  const body = json as Partial<ErrorResponse> | null;
  const errors: ErrorItem[] =
    body && Array.isArray(body.errors) && body.errors.length
      ? body.errors
      : [{ field: null, code: `HTTP_${response.status}`, message_de: '', message_en: '' }];
  if (
    response.status === 401 &&
    ['TOKEN_EXPIRED', 'TOKEN_INVALID'].includes(errors[0]?.code ?? '')
  ) {
    sessionEnded();
  }
  const retry = response.headers.get('Retry-After');
  throw new ApiError(
    response.status,
    errors,
    requestId,
    retry ? Number(retry) : null,
    body?.error_id ?? null,
  );
}

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await apiRequest<T>(path, { signal })).data;
}

export async function apiPost<T>(path: string, body?: unknown): Promise<ApiResult<T>> {
  return apiRequest<T>(path, { method: 'POST', body: body ?? {} });
}

/** Download a file (quote PDF/Excel) with the login header and save it under the name the
 *  API gives (Content-Disposition). Nothing is stored except the user's own download. */
export async function apiDownload(path: string, fallbackName: string): Promise<void> {
  const headers = {
    'Accept-Language': i18n.language.startsWith('en') ? 'en' : 'de',
    ...(await authHeaders()),
  };
  const response = await fetch(`${window.location.origin}/api${path}`, {
    headers,
    credentials: 'omit',
  });
  if (!response.ok) {
    let errors: ErrorItem[];
    try {
      errors = ((await response.json()) as ErrorResponse).errors ?? [];
    } catch {
      errors = [];
    }
    throw new ApiError(
      response.status,
      errors.length
        ? errors
        : [{ field: null, code: `HTTP_${response.status}`, message_de: '', message_en: '' }],
      response.headers.get('X-Request-ID'),
    );
  }
  const name =
    /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ??
    fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
