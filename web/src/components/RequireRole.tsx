import type { ReactNode } from 'react';
import { useAuth } from '../auth/context';
import type { Role } from '../auth/session';
import { NoAccessPage } from './SimplePages';

/** Route guard: the page only for these roles (the API checks again on every call). */
export function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  return roles.includes(user.role) ? <>{children}</> : <NoAccessPage />;
}
