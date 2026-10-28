import { useTranslation } from 'react-i18next';
import { Navigate, useLocation, useParams } from 'react-router';
import { ApiError } from '../../api/client';
import { useGuestQuote, useGuestRequest, useQuote } from '../../api/hooks';
import type { QuoteResponse } from '../../api/types';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { NotFoundPage } from '../../components/SimplePages';
import { usePageTitle } from '../../components/usePageTitle';
import { type BackLink, QuoteView } from './QuoteView';

type Query = { isLoading: boolean; error: unknown; data?: unknown; refetch: () => unknown };

function state(query: Query) {
  if (query.isLoading) return <Loading />;
  if (query.error instanceof ApiError && query.error.status === 404) return <NotFoundPage />;
  if (query.error && !query.data)
    return <ErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  return null;
}

export function CustomerQuotePage() {
  const { quoteNo = '' } = useParams();
  const { t } = useTranslation();
  usePageTitle(t('quote.title', { no: quoteNo }));
  const query = useQuote(quoteNo);
  const shown = state(query);
  if (shown || !query.data) return shown;
  return <QuoteView quote={query.data} back={{ to: '/quotes', label: t('back.myQuotes') }} />;
}

/** Back from a guest page: to the result page when the guest came from there (its answer
 *  travels in the link's state), otherwise to the start page. */
function guestBack(location: ReturnType<typeof useLocation>, t: (k: string) => string): BackLink {
  const answer = (location.state as { answer?: QuoteResponse } | null)?.answer;
  return answer
    ? { to: '/request/result', label: t('back.result'), state: { answer } }
    : { to: '/', label: t('back.home') };
}

/** The guest's private link /guest/:token: every option of the request side by side. */
export function GuestRequestPage() {
  const { token = '' } = useParams();
  const { t } = useTranslation();
  const location = useLocation();
  usePageTitle(t('request.guestResult.title'));
  const query = useGuestRequest(token);
  const shown = state(query);
  if (shown || !query.data) return shown;
  const [first] = query.data.options;
  if (!first) return <NotFoundPage />;
  return (
    <QuoteView
      quote={first}
      requestToken={token}
      allOptions={query.data.options}
      back={guestBack(location, t)}
    />
  );
}

/** An older per-option guest link /quote/:token: leads to the request's page. */
export function GuestQuotePage() {
  const { token = '' } = useParams();
  const { t } = useTranslation();
  const location = useLocation();
  usePageTitle(t('request.guestResult.title'));
  const query = useGuestQuote(token);
  const shown = state(query);
  if (shown || !query.data) return shown;
  if (query.data.guest_request_link)
    return <Navigate to={query.data.guest_request_link} state={location.state} replace />;
  return <QuoteView quote={query.data} token={token} back={guestBack(location, t)} />;
}
