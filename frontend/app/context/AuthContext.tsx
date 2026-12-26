'use client';

import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { auth, AUTH_EXPIRED_EVENT, hasSession } from '@/app/lib/api';
import type { User } from '@/app/lib/types';
import { clearMemorialDraft } from '@/components/memorial-form/draftStorageKey';

interface AuthCtx {
  user: User | null;
  loading: boolean;
  error: string | null;
  isAuthenticated: boolean;
  /** The password was right and the account also needs a code from an authenticator app. */
  needsCode: boolean;
  login: (email: string, password: string, code?: string) => Promise<boolean>;
  register: (email: string, password: string, display_name: string, accept_terms: boolean) => Promise<boolean>;
  logout: () => void;
}

const AuthContext = createContext<AuthCtx>({
  user: null,
  loading: true,
  error: null,
  isAuthenticated: false,
  needsCode: false,
  login: async () => false,
  register: async () => false,
  logout: () => {},
});

export const useAuthContext = () => useContext(AuthContext);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser]       = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState<string | null>(null);
  const [needsCode, setNeedsCode] = useState(false);

  const fetchMe = useCallback(async () => {
    if (!hasSession()) { setUser(null); setLoading(false); return; }
    const res = await auth.me();
    if (res.success) {
      setUser(res.data);
    } else {
      setUser(null);
    }
    setLoading(false);
  }, []);

  // eslint-disable-next-line react-hooks/set-state-in-effect -- initial session bootstrap
  useEffect(() => { fetchMe(); }, [fetchMe]);

  // Session could not be refreshed — drop the user so guards redirect
  useEffect(() => {
    const onExpired = () => { setUser(null); setLoading(false); };
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
  }, []);

  const login = useCallback(async (email: string, password: string, code = '') => {
    setLoading(true);
    setError(null);
    const res = await auth.login(email, password, code);
    setNeedsCode(!res.success && (res.code === 'OTP_REQUIRED' || res.code === 'OTP_INVALID'));
    if (!res.success) {
      setError(res.code === 'OTP_REQUIRED' ? null : res.error);
      setLoading(false);
      return false;
    }
    await fetchMe();
    return true;
  }, [fetchMe]);

  const register = useCallback(async (email: string, password: string, display_name: string, accept_terms: boolean) => {
    setLoading(true);
    setError(null);
    const res = await auth.register({ email, password, display_name, accept_terms });
    if (!res.success) {
      setError(res.error ?? null);
      setLoading(false);
      return false;
    }
    return login(email, password);
  }, [login]);

  const logout = useCallback(() => {
    auth.logout();
    clearMemorialDraft();
    setUser(null);
    setError(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, error, isAuthenticated: !!user, needsCode, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
