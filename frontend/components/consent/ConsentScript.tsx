'use client';

import { useEffect } from 'react';
import Script, { type ScriptProps } from 'next/script';
import { markScriptLoaded, useConsent } from '@/components/consent/ConsentProvider';
import type { OptionalCategory } from '@/components/consent/consentModel';

interface ConsentScriptProps extends ScriptProps {
  category: OptionalCategory;
}

/**
 * The only sanctioned way to add a third-party tag (analytics, ads, pixels):
 *   <ConsentScript category="analytics" src="https://…" strategy="afterInteractive" />
 * Nothing is requested until the visitor allows that category. Withdrawing it reloads the page
 * so the script stops, and the cookies listed for the category in STORAGE_REGISTRY are deleted.
 */
export const ConsentScript = ({ category, ...props }: ConsentScriptProps) => {
  const { has } = useConsent();
  const granted = has(category);
  useEffect(() => {
    if (granted) markScriptLoaded(category);
  }, [granted, category]);
  return granted ? <Script {...props} /> : null;
};

/**
 * Runs `effect` only while `category` is allowed, and its cleanup when consent is withdrawn —
 * for integrations that are started from code rather than a script tag.
 */
export const useConsentEffect = (category: OptionalCategory, effect: () => void | (() => void)) => {
  const { has } = useConsent();
  const granted = has(category);
  useEffect(() => {
    if (!granted) return;
    markScriptLoaded(category);
    return effect();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-run on consent changes only
  }, [granted, category]);
};
