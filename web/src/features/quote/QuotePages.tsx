import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { ApiError } from '../../api/client';
import { useGuestQuote, useQuote } from '../../api/hooks';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { NotFoundPage } from '../../components/SimplePages';
import { usePageTitle } from '../../components/usePageTitle';
import { QuoteView } from './QuoteView';

function Result({ query, token }: { query: ReturnType<typeof useQuote>; token?: string }) {
  if (query.isLoading) return <Loading />;
  if (query.error instanceof ApiError && query.error.status === 404) return <NotFoundPage />;
  if (query.error && !query.data)
    return <ErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data) return null;
  return <QuoteView quote={query.data} token={token} />;
}

export function CustomerQuotePage() {
  const { quoteNo = '' } = useParams();
  const { t } = useTranslation();
  usePageTitle(t('quote.title', { no: quoteNo }));
  return <Result query={useQuote(quoteNo)} />;
}

/** The guest's private link /quote/:token (same view, no other options, no changes). */
export function GuestQuotePage() {
  const { token = '' } = useParams();
  const { t } = useTranslation();
  usePageTitle(t('request.guestResult.title'));
  return <Result query={useGuestQuote(token)} token={token} />;
}
