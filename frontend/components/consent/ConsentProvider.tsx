'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { API_BASE } from '@/app/lib/config';
import {
  acceptAll as acceptAllState,
  deniedCategories,
  fromChoices,
  parseConsent,
  rejectAll as rejectAllState,
  revokedCategories,
  type Category,
  type ConsentChoices,
  type ConsentState,
} from '@/components/consent/consentModel';
import {
  newConsentId,
  purgeCategories,
  readConsent,
  readConsentCookie,
  writeConsent,
} from '@/components/consent/consentStorage';
import { CookieBanner } from '@/components/consent/CookieBanner';
import { CookieSettingsDialog } from '@/components/consent/CookieSettingsDialog';

/** Window event fired after every change of the consent choice (detail: the new ConsentState). */
export const CONSENT_CHANGE_EVENT = 'eol:consent-change';

/** Categories whose third-party script has run on this page (set by ConsentScript). */
const loadedScripts = new Set<Category>();
export const markScriptLoaded = (category: Category) => loadedScripts.add(category);

interface ConsentContextValue {
  /** The visitor's choice; null until they make one (or after it expired / the policy changed). */
  consent: ConsentState | null;
  /** False during server render and the first client render: nothing is known yet. */
  ready: boolean;
  has: (category: Category) => boolean;
  acceptAll: () => void;
  rejectAll: () => void;
  save: (choices: ConsentChoices) => void;
  settingsOpen: boolean;
  openSettings: () => void;
  closeSettings: () => void;
}

const ConsentContext = createContext<ConsentContextValue | null>(null);

export const useConsent = (): ConsentContextValue => {
  const ctx = useContext(ConsentContext);
  if (!ctx) throw new Error('useConsent must be used inside ConsentProvider');
  return ctx;
};

/** Anonymous evidence of the choice (GDPR Art. 7(1)). Fire-and-forget: the choice applies either way. */
const logConsent = (state: ConsentState, withdrawn: boolean) => {
  fetch(`${API_BASE}/consent/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'omit',
    keepalive: true,
    body: JSON.stringify({
      consent_id: state.id,
      policy_version: state.version,
      action: withdrawn ? 'withdraw' : state.action,
      categories: state.categories,
    }),
  }).catch(() => { /* offline or blocked: the cookie still holds the choice */ });
};

/**
 * The consent cookie as an external store. Server snapshot is null ("not known yet"), so the server
 * render and hydration never show the banner; the client snapshot is the raw cookie string.
 * Re-read on our own change event and when the tab becomes visible (a choice made in another tab).
 */
const subscribe = (onChange: () => void) => {
  const onVisible = () => { if (document.visibilityState === 'visible') onChange(); };
  window.addEventListener(CONSENT_CHANGE_EVENT, onChange);
  document.addEventListener('visibilitychange', onVisible);
  return () => {
    window.removeEventListener(CONSENT_CHANGE_EVENT, onChange);
    document.removeEventListener('visibilitychange', onVisible);
  };
};
const getServerSnapshot = (): string | null => null;

interface ConsentProviderProps {
  children: React.ReactNode;
}

/**
 * Site-wide cookie consent: holds the choice, applies it (clears refused storage, unlocks gated
 * features and scripts), shows the banner until a choice is made and the settings dialog on demand.
 */
export const ConsentProvider = ({ children }: ConsentProviderProps) => {
  const raw = useSyncExternalStore(subscribe, readConsentCookie, getServerSnapshot);
  const ready = raw !== null;
  const consent = useMemo(() => (raw ? parseConsent(raw) : null), [raw]);
  const [settingsOpen, setSettingsOpen] = useState(false);

  // Apply the choice to browser storage: whatever is not allowed is removed. A cookie that no longer
  // counts (expired, or given for an older policy version) means nothing optional is allowed.
  useEffect(() => {
    if (raw) purgeCategories(deniedCategories(consent));
  }, [raw, consent]);

  const commit = useCallback((build: (id: string) => ConsentState) => {
    const prev = readConsent();
    const next = build(prev?.id ?? newConsentId());
    const revoked = revokedCategories(prev, next);
    writeConsent(next);
    purgeCategories(deniedCategories(next));
    setSettingsOpen(false);
    // Notifies the external store above (and any non-React listener) of the new choice.
    window.dispatchEvent(new CustomEvent<ConsentState>(CONSENT_CHANGE_EVENT, { detail: next }));
    logConsent(next, revoked.length > 0);
    // A third-party script cannot be unloaded: reload so it stops running.
    if (revoked.some((c) => loadedScripts.has(c))) window.setTimeout(() => window.location.reload(), 150);
  }, []);

  const value = useMemo<ConsentContextValue>(() => ({
    consent,
    ready,
    has: (category) => category === 'necessary' || consent?.categories[category] === true,
    acceptAll: () => commit((id) => acceptAllState(id)),
    rejectAll: () => commit((id) => rejectAllState(id)),
    save: (choices) => commit((id) => fromChoices(choices, id)),
    settingsOpen,
    openSettings: () => setSettingsOpen(true),
    closeSettings: () => setSettingsOpen(false),
  }), [consent, ready, settingsOpen, commit]);

  return (
    <ConsentContext.Provider value={value}>
      {children}
      {ready && !consent && <CookieBanner hidden={settingsOpen} />}
      {settingsOpen && <CookieSettingsDialog key={consent?.timestamp ?? 'none'} />}
    </ConsentContext.Provider>
  );
};

