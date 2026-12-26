'use client';

import { createContext, useContext, useState, useCallback } from 'react';
import { useRouter } from 'next/navigation';

export type AuthTab = 'login' | 'register';

interface ModalCtx {
  isCreateOpen: boolean;
  /** Tab the dialog opens on. */
  authTab: AuthTab;
  authRedirectTo: string;
  openCreate: () => void;
  closeCreate: () => void;
  handleCreateClick: () => void;
  openAuth: (redirectTo?: string, tab?: AuthTab) => void;
}

const ModalContext = createContext<ModalCtx>({
  isCreateOpen: false,
  authTab: 'login',
  authRedirectTo: '/memorial/new',
  openCreate: () => {},
  closeCreate: () => {},
  handleCreateClick: () => {},
  openAuth: () => {},
});

export const useModal = () => useContext(ModalContext);

export function ModalProvider({ children }: { children: React.ReactNode }) {
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [authRedirectTo, setAuthRedirectTo] = useState('/memorial/new');
  const [authTab, setAuthTab] = useState<AuthTab>('login');
  const router = useRouter();

  const openCreate = useCallback(() => {
    setAuthTab('register');
    setAuthRedirectTo('/memorial/new');
    setIsCreateOpen(true);
  }, []);

  const closeCreate = useCallback(() => setIsCreateOpen(false), []);

  // If already logged in → go straight to /memorial/new, else open modal
  const handleCreateClick = useCallback(() => {
    const token = typeof window !== 'undefined' && localStorage.getItem('access');
    if (token) {
      router.push('/memorial/new');
    } else {
      setAuthTab('register');
      setAuthRedirectTo('/memorial/new');
      setIsCreateOpen(true);
    }
  }, [router]);

  // Open the dialog with its own redirect; plain sign-in unless a new account is more likely
  const openAuth = useCallback((redirectTo = '/', tab: AuthTab = 'login') => {
    setAuthTab(tab);
    setAuthRedirectTo(redirectTo);
    setIsCreateOpen(true);
  }, []);

  return (
    <ModalContext.Provider value={{ isCreateOpen, authTab, authRedirectTo, openCreate, closeCreate, handleCreateClick, openAuth }}>
      {children}
    </ModalContext.Provider>
  );
}
