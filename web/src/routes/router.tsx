import { Suspense } from 'react';
import { createBrowserRouter, type RouteObject } from 'react-router';
import { Layout } from '../components/Layout';
import { Loading } from '../components/Loading';
import { RequireRole } from '../components/RequireRole';
import { NotFoundPage, NoAccessPage } from '../components/SimplePages';
import { AgbPage, DatenschutzPage, ImpressumPage } from '../features/legal/LegalPages';
import { HomePage } from './HomePage';
import {
  AnalystQuotePage,
  CustomerQuotePage,
  GuestQuotePage,
  GuestRequestPage,
  GuestResultPage,
  MyQuotesPage,
  QueuePage,
  RequestPage,
  UnpricedRequestPage,
  UsersPage,
} from './lazyPages';

const analyst = (element: React.ReactNode) => (
  <RequireRole roles={['ANALYST', 'ADMIN']}>
    <Suspense fallback={<Loading />}>{element}</Suspense>
  </RequireRole>
);

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <HomePage /> },
      {
        path: 'request',
        element: (
          <RequireRole roles={['CUSTOMER', 'GUEST']}>
            <RequestPage />
          </RequireRole>
        ),
      },
      { path: 'request/result', element: <GuestResultPage /> },
      {
        path: 'quotes',
        element: (
          <RequireRole roles={['CUSTOMER']}>
            <MyQuotesPage />
          </RequireRole>
        ),
      },
      {
        path: 'quotes/:quoteNo',
        element: (
          <RequireRole roles={['CUSTOMER']}>
            <CustomerQuotePage />
          </RequireRole>
        ),
      },
      { path: 'guest/:token', element: <GuestRequestPage /> },
      { path: 'quote/:token', element: <GuestQuotePage /> },
      { path: 'analyst', element: analyst(<QueuePage />) },
      { path: 'analyst/quotes/:quoteNo', element: analyst(<AnalystQuotePage />) },
      { path: 'analyst/requests/:requestId', element: analyst(<UnpricedRequestPage />) },
      {
        path: 'admin/users',
        element: (
          <RequireRole roles={['ADMIN']}>
            <Suspense fallback={<Loading />}>
              <UsersPage />
            </Suspense>
          </RequireRole>
        ),
      },
      { path: 'impressum', element: <ImpressumPage /> },
      { path: 'datenschutz', element: <DatenschutzPage /> },
      { path: 'agb', element: <AgbPage /> },
      { path: 'no-access', element: <NoAccessPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
];

export const createRouter = () => createBrowserRouter(routes);
