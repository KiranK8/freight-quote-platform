import { lazy } from 'react';

// Every feature is loaded when it is first opened: the first page stays small (the date
// picker and form library only come with the request form, the analyst screens only for
// analysts). Named exports are wrapped because React.lazy expects a default export.
export const RequestPage = lazy(() =>
  import('../features/request/RequestPage').then((m) => ({ default: m.RequestPage })),
);
export const GuestResultPage = lazy(() =>
  import('../features/request/GuestResultPage').then((m) => ({ default: m.GuestResultPage })),
);
export const MyQuotesPage = lazy(() =>
  import('../features/myquotes/MyQuotesPage').then((m) => ({ default: m.MyQuotesPage })),
);
export const CustomerQuotePage = lazy(() =>
  import('../features/quote/QuotePages').then((m) => ({ default: m.CustomerQuotePage })),
);
export const GuestRequestPage = lazy(() =>
  import('../features/quote/QuotePages').then((m) => ({ default: m.GuestRequestPage })),
);
export const GuestQuotePage = lazy(() =>
  import('../features/quote/QuotePages').then((m) => ({ default: m.GuestQuotePage })),
);
export const QueuePage = lazy(() => import('../features/analyst/QueuePage'));
export const AnalystQuotePage = lazy(() => import('../features/analyst/AnalystQuotePage'));
export const UnpricedRequestPage = lazy(() => import('../features/analyst/UnpricedRequestPage'));
export const UsersPage = lazy(() => import('../features/admin/UsersPage'));
