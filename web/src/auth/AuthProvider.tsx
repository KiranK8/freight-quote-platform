import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { clearDraft } from '../features/request/draft';
import { AuthContext } from './context';
import { currentUser, type DevUser, isDevAuth, setCurrentUser } from './session';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<DevUser>(currentUser());
  const switchUser = useCallback(
    (id: string) => {
      // Another person: nothing of the previous user may stay visible (decision 109).
      queryClient.clear();
      clearDraft();
      setUser(setCurrentUser(id));
    },
    [queryClient],
  );
  const value = useMemo(() => ({ user, isDev: isDevAuth, switchUser }), [user, switchUser]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
