import { createContext, useContext } from 'react';
import type { Me } from '../api/types';
import type { Role } from './session';

export interface AuthState {
  /** the login check at start is done (until then everybody is a GUEST) */
  ready: boolean;
  /** GUEST when nobody is logged in */
  role: Role;
  me: Me | null;
  /** logged in, but an administrator has not linked a customer yet */
  pending: boolean;
  login: () => void;
  register: () => void;
  logout: () => void;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error('useAuth outside AuthProvider');
  return state;
}
