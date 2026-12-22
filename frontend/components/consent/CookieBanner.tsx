'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useConsent } from '@/components/consent/ConsentProvider';
import { BTN_PRIMARY, BTN_SECONDARY, FOCUS, LINK } from '@/components/ui/styles';

interface CookieBannerProps {
  /** Kept mounted but hidden while the settings dialog is open, so focus can return to it. */
  hidden?: boolean;
}

const LEAVE_MS = 200;

/**
 * First-visit notice: a compact card at the bottom of the screen. Not modal — the page stays usable
 * and nothing optional runs until a choice is made. Refusing is exactly as easy as accepting.
 */
export const CookieBanner = ({ hidden = false }: CookieBannerProps) => {
  const { acceptAll, rejectAll, openSettings } = useConsent();
  const [leaving, setLeaving] = useState(false);

  const choose = (action: () => void) => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) { action(); return; }
    setLeaving(true);
    window.setTimeout(action, LEAVE_MS);
  };

  return (
    <section
      aria-labelledby="cookie-banner-title"
      aria-describedby="cookie-banner-text"
      hidden={hidden}
      className={`fixed z-[90] inset-x-3 bottom-3 mb-[env(safe-area-inset-bottom)] sm:inset-x-auto sm:right-6 sm:bottom-6 sm:w-[440px] bg-white text-ink rounded-tile shadow-dialog p-5 sm:p-6 ${
        leaving ? 'consent-out pointer-events-none' : 'consent-in'
      }`}
    >
      <h2 id="cookie-banner-title" className="type-action font-display font-medium">We use cookies</h2>
      <p id="cookie-banner-text" className="mt-2 type-caption text-muted">
        Necessary cookies keep the site working and your account safe. Optional ones, like keeping an
        unfinished memorial draft on this device, only run if you allow them.{' '}
        <Link href="/cookies" className={LINK}>Cookie Policy</Link>
      </p>
      <div className="mt-4 flex flex-col sm:flex-row gap-2">
        <button type="button" onClick={() => choose(acceptAll)} className={`${BTN_PRIMARY} w-full sm:w-auto`}>
          Accept All
        </button>
        <button type="button" onClick={() => choose(rejectAll)} className={`${BTN_SECONDARY} w-full sm:w-auto`}>
          Reject Non-Essential
        </button>
      </div>
      <button
        type="button"
        onClick={openSettings}
        aria-haspopup="dialog"
        className={`mt-3 min-h-11 w-full sm:w-auto type-caption font-medium text-ink underline underline-offset-4 decoration-ink/30 hover:decoration-ink rounded-sm ${FOCUS}`}
      >
        Cookie Settings
      </button>
    </section>
  );
};
