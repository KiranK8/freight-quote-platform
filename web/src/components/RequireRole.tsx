import type { ReactNode } from 'react';
import { useAuth } from '../auth/context';
import type { Role } from '../auth/session';
import { Loading } from './Loading';
import { NoAccessPage, PendingPage } from './SimplePages';

/** Route guard: the page only for these roles (the API checks again on every call). An
 *  account an administrator has not linked yet sees "your account is being checked". */
export function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { ready, role, pending } = useAuth();
  if (!ready) return <Loading />;
  if (pending && role === 'CUSTOMER') return <PendingPage />;
  return roles.includes(role) ? <>{children}</> : <NoAccessPage />;
}
