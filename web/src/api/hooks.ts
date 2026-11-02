// Server state with TanStack Query: one hook per API call. Data is cached per key and
// shared by all components; switching the user clears the cache (src/auth).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiGet, apiPost, apiRequest } from './client';
import type {
  ActionResult,
  AnalystQueue,
  AnalystQuoteDetail,
  AnalystQuoteView,
  AnalystSummary,
  CompanyProfile,
  DeclineReason,
  GuestRequest,
  LocationSearch,
  FormOptions,
  Me,
  PickupDates,
  PostcodeInfo,
  PreviewMeasures,
  PreviewMeasuresBody,
  QuoteDetail,
  QuoteList,
  QuoteRequestBody,
  QuoteResponse,
  QuoteStatus,
  QuoteTerms,
} from './types';

const PENDING_REFRESH_MS = 60_000;

export const companyQuery = {
  queryKey: ['company'],
  queryFn: ({ signal }: { signal: AbortSignal }) =>
    apiGet<CompanyProfile>('/v1/reference/company', signal),
  staleTime: 60 * 60_000,
};
export const useCompany = () => useQuery(companyQuery);

export const useMe = (enabled: boolean) =>
  useQuery({
    queryKey: ['me'],
    queryFn: ({ signal }) => apiGet<Me>('/v1/me', signal),
    enabled,
    retry: false,
    staleTime: 5 * 60_000,
  });

export const formOptionsQuery = {
  queryKey: ['form-options'],
  queryFn: ({ signal }: { signal: AbortSignal }) =>
    apiGet<FormOptions>('/v1/reference/form-options', signal),
  staleTime: 10 * 60_000,
};
export const useFormOptions = () => useQuery(formOptionsQuery);

export const useTerms = (language: string) =>
  useQuery({
    queryKey: ['terms', language],
    queryFn: ({ signal }) =>
      apiGet<QuoteTerms>(`/v1/reference/terms?lang=${language === 'en' ? 'en' : 'de'}`, signal),
    staleTime: 60 * 60_000,
  });

export const usePostcode = (plz: string) =>
  useQuery({
    queryKey: ['postcode', plz],
    queryFn: ({ signal }) => apiGet<PostcodeInfo>(`/v1/postcodes/${plz}`, signal),
    enabled: /^\d{5}$/.test(plz),
    retry: false,
    staleTime: 60 * 60_000,
  });

/** Suggestions of the "Postcode or city" field (contract 1.7); the caller debounces. */
export const useLocationSearch = (q: string, language: string) =>
  useQuery({
    queryKey: ['locations', q, language],
    queryFn: ({ signal }) =>
      apiGet<LocationSearch>(
        `/v1/locations/search?${new URLSearchParams({ q, lang: language.startsWith('en') ? 'en' : 'de' })}`,
        signal,
      ),
    enabled: q.trim().length >= 2,
    retry: false,
    staleTime: 60 * 60_000,
    placeholderData: keepPreviousData,
  });

/** Every postcode of one place ("show all N postcodes"). */
export const useLocationPostcodes = (place: { city: string; state: string | null } | null) =>
  useQuery({
    queryKey: ['location-postcodes', place],
    queryFn: ({ signal }) =>
      apiGet<LocationSearch>(
        `/v1/locations/postcodes?${new URLSearchParams({
          place: place?.city ?? '',
          ...(place?.state ? { state: place.state } : {}),
        })}`,
        signal,
      ),
    enabled: place !== null,
    staleTime: 60 * 60_000,
  });

export const usePickupDates = (plz: string) =>
  useQuery({
    queryKey: ['pickup-dates', plz],
    queryFn: ({ signal }) =>
      apiGet<PickupDates>(
        /^\d{5}$/.test(plz)
          ? `/v1/reference/pickup-dates?plz=${plz}`
          : '/v1/reference/pickup-dates',
        signal,
      ),
    retry: false,
    staleTime: 10 * 60_000,
    placeholderData: keepPreviousData,
  });

/** Refresh every 60 s while the price is being checked (decision 110). */
const pendingRefresh = (status: QuoteStatus | undefined) =>
  status === 'PENDING_APPROVAL' ? PENDING_REFRESH_MS : false;

export const useQuote = (quoteNo: string) =>
  useQuery({
    queryKey: ['quote', quoteNo],
    queryFn: ({ signal }) => apiGet<QuoteDetail>(`/v1/quotes/${quoteNo}`, signal),
    retry: false,
    refetchInterval: (query) => pendingRefresh(query.state.data?.status),
  });

export const useGuestQuote = (token: string) =>
  useQuery({
    queryKey: ['guest-quote', token],
    queryFn: ({ signal }) => apiGet<QuoteDetail>(`/v1/guest/quotes/${token}`, signal),
    retry: false,
    refetchInterval: (query) => pendingRefresh(query.state.data?.status),
  });

export const useQuoteRequest = (quoteNo: string | null) =>
  useQuery({
    queryKey: ['quote-request', quoteNo],
    queryFn: ({ signal }) => apiGet<QuoteRequestBody>(`/v1/quotes/${quoteNo}/request`, signal),
    enabled: !!quoteNo,
    retry: false,
  });

export const useMyQuotes = (status: string | null, limit: number, offset: number) =>
  useQuery({
    queryKey: ['my-quotes', status, limit, offset],
    queryFn: ({ signal }) => {
      const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (status) query.set('status', status);
      return apiGet<QuoteList>(`/v1/quotes?${query}`, signal);
    },
    placeholderData: keepPreviousData,
  });

export const useQueue = () =>
  useQuery({
    queryKey: ['queue'],
    queryFn: ({ signal }) => apiGet<AnalystQueue>('/v1/analyst/queue?limit=200', signal),
    refetchInterval: PENDING_REFRESH_MS,
  });

export const useAnalystSummary = () =>
  useQuery({
    queryKey: ['analyst-summary'],
    queryFn: ({ signal }) => apiGet<AnalystSummary>('/v1/analyst/summary', signal),
    refetchInterval: PENDING_REFRESH_MS,
  });

/** Measures of the goods being entered (contract 1.6, no prices). The caller debounces the
 *  body (500 ms); null = nothing complete to measure yet. */
export const usePreviewMeasures = (body: PreviewMeasuresBody | null) =>
  useQuery({
    queryKey: ['preview-measures', body],
    queryFn: async ({ signal }) =>
      (
        await apiRequest<PreviewMeasures>('/v1/preview/measures', {
          method: 'POST',
          body,
          signal,
        })
      ).data,
    enabled: body !== null,
    retry: false,
    staleTime: 5 * 60_000,
    placeholderData: keepPreviousData,
  });

export const useAnalystQuote = (quoteNo: string) =>
  useQuery({
    queryKey: ['analyst-quote', quoteNo],
    queryFn: ({ signal }) => apiGet<AnalystQuoteDetail>(`/v1/analyst/quotes/${quoteNo}`, signal),
    retry: false,
  });

export const useAnalystRequest = (requestId: string | null | undefined) =>
  useQuery({
    queryKey: ['analyst-request', requestId],
    queryFn: ({ signal }) => apiGet<AnalystQuoteView>(`/v1/analyst/requests/${requestId}`, signal),
    enabled: !!requestId,
    retry: false,
  });

export const useSubmitQuote = () =>
  useMutation({
    mutationFn: (body: QuoteRequestBody) => apiPost<QuoteResponse>('/v1/quotes', body),
  });

/** Whose quote: a customer's (quote number), an option of a guest's request (request
 *  token + quote number, contract 1.5) or an older per-option guest link (token). */
export interface QuoteTarget {
  quoteNo?: string | null;
  requestToken?: string;
  token?: string;
}

/** API path of a quote for actions and documents. */
export function quoteBase(target: QuoteTarget): string {
  if (target.requestToken)
    return `/v1/guest/requests/${target.requestToken}/quotes/${target.quoteNo}`;
  if (target.token) return `/v1/guest/quotes/${target.token}`;
  return `/v1/quotes/${target.quoteNo}`;
}

export const useGuestRequest = (token: string) =>
  useQuery({
    queryKey: ['guest-request', token],
    queryFn: ({ signal }) => apiGet<GuestRequest>(`/v1/guest/requests/${token}`, signal),
    retry: false,
    refetchInterval: (query) =>
      query.state.data?.options.some((o) => o.status === 'PENDING_APPROVAL')
        ? pendingRefresh('PENDING_APPROVAL')
        : false,
  });

/** Accept / decline (see QuoteTarget). */
export function useQuoteActions(target: QuoteTarget) {
  const client = useQueryClient();
  const base = quoteBase(target);
  const refresh = () => client.invalidateQueries();
  const accept = useMutation({
    mutationFn: (option: string) => apiPost<ActionResult>(`${base}/accept`, { option }),
    onSettled: refresh,
  });
  const decline = useMutation({
    mutationFn: (v: { reason: DeclineReason; text: string | null }) =>
      apiPost<ActionResult>(`${base}/decline`, v),
    onSettled: refresh,
  });
  return { accept, decline };
}

export function useAnalystActions(quoteNo: string) {
  const client = useQueryClient();
  const base = `/v1/analyst/quotes/${quoteNo}`;
  const refresh = () => client.invalidateQueries();
  return {
    approve: useMutation({
      mutationFn: (note: string | null) => apiPost<ActionResult>(`${base}/approve`, { note }),
      onSettled: refresh,
    }),
    reject: useMutation({
      mutationFn: (v: { reason: string; customer_message: string }) =>
        apiPost<ActionResult>(`${base}/reject`, v),
      onSettled: refresh,
    }),
    reprice: useMutation({
      mutationFn: () => apiPost<ActionResult>(`${base}/reprice`),
      onSettled: refresh,
    }),
  };
}
