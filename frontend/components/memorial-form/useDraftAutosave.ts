'use client';

import { useEffect, useRef, useState } from 'react';
import type { PackageType } from '@/app/lib/types';
import { useConsent } from '@/components/consent/ConsentProvider';
import { DRAFT_STORAGE_KEY as KEY } from './draftStorageKey';
import { EMPTY_FORM, type FormState } from './formTypes';
/** Older unsaved text is not worth restoring (and may belong to a finished memorial). */
const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;

interface Stored {
  form: FormState;
  /** Plan chosen on the first step (absent in drafts saved before plans came first). */
  plan?: PackageType;
  savedAt: number;
  /** Id of the account that wrote the draft; another account never sees it. */
  owner: string;
}

function read(owner: string): Stored | null {
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Stored>;
    if (!parsed?.form || parsed.owner !== owner) {
      // Someone else's (or an unowned pre-fix) draft: drop it rather than show it.
      window.localStorage.removeItem(KEY);
      return null;
    }
    if (typeof parsed.savedAt !== 'number' || Date.now() - parsed.savedAt > MAX_AGE_MS) return null;
    const plan = parsed.plan === 'premium' || parsed.plan === 'standard' ? parsed.plan : undefined;
    return { form: { ...EMPTY_FORM, ...parsed.form }, plan, savedAt: parsed.savedAt, owner };
  } catch {
    return null;
  }
}

const isEmpty = (f: FormState) =>
  !f.first_name.trim() && !f.last_name.trim() && !f.biography.trim() && f.timeline.length === 0 && f.awards.length === 0;

/**
 * Keeps the unsent text of a new memorial in this browser, so a refresh, a closed tab or a phone
 * call does not lose a half-written story. Photos cannot be kept (files don't survive a reload).
 *
 * This is a Functional storage item: it runs only while the visitor allows Functional cookies.
 * Withdrawing that consent deletes the stored draft (see consentCategories.ts STORAGE_REGISTRY).
 */
export function useDraftAutosave(
  form: FormState,
  plan: PackageType,
  restore: (f: FormState, plan?: PackageType) => void,
  enabled: boolean,
  /** Signed-in user's id; nothing is read or written until it is known. */
  ownerId: string | null,
) {
  const { has } = useConsent();
  const allowed = has('functional');
  const active = enabled && allowed && !!ownerId;
  const [restoredAt, setRestoredAt] = useState<number | null>(null);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const ready = useRef(false);

  // Restore once, on mount.
  useEffect(() => {
    if (!active) { ready.current = false; return; }
    const stored = read(ownerId as string);
    if (stored && !isEmpty(stored.form)) {
      restore(stored.form, stored.plan);
      // eslint-disable-next-line react-hooks/set-state-in-effect -- a one-time read of browser storage
      setRestoredAt(stored.savedAt);
    }
    ready.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, ownerId]);

  // Save, debounced.
  useEffect(() => {
    if (!active || !ready.current) return;
    const t = window.setTimeout(() => {
      try {
        if (isEmpty(form)) {
          window.localStorage.removeItem(KEY);
        } else {
          const now = Date.now();
          window.localStorage.setItem(
            KEY, JSON.stringify({ form, plan, savedAt: now, owner: ownerId as string } satisfies Stored),
          );
          setSavedAt(now);
        }
      } catch {
        // Storage full or blocked (private mode): the form still works, it just isn't kept.
      }
    }, 600);
    return () => window.clearTimeout(t);
  }, [form, plan, active, ownerId]);

  const clear = () => {
    try { window.localStorage.removeItem(KEY); } catch { /* nothing to clear */ }
    setRestoredAt(null);
  };

  return { allowed, restoredAt, savedAt, clear, dismissRestored: () => setRestoredAt(null) };
}
