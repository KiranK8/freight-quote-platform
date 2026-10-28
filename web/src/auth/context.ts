import { createContext, useContext } from 'react';
import type { DevUser } from './session';

export interface AuthState {
  user: DevUser;
  isDev: boolean;
  switchUser: (id: string) => void;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error('useAuth outside AuthProvider');
  return state;
}
