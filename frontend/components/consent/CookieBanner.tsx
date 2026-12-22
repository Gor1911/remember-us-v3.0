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
 * First-visit notice, centred at the bottom of the screen. Not modal — the page stays usable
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

  // Centred at the bottom: a card on phones and tablets, a 1000px bar (text left, actions right) from lg.
  // Centring uses auto margins, not a transform, so the slide-in animation keeps its transform.
  return (
    <section
      aria-labelledby="cookie-banner-title"
      aria-describedby="cookie-banner-text"
      hidden={hidden}
      className={`fixed z-[90] inset-x-3 bottom-3 mb-[env(safe-area-inset-bottom)] mx-auto sm:bottom-6 sm:max-w-[560px] lg:max-w-[1000px] bg-white text-ink rounded-tile shadow-dialog p-4 sm:p-6 lg:flex lg:items-center lg:gap-8 ${
        leaving ? 'consent-out pointer-events-none' : 'consent-in'
      }`}
    >
      <div className="min-w-0 lg:flex-1">
        <h2 id="cookie-banner-title" className="type-action font-display font-medium">We use cookies</h2>
        <p id="cookie-banner-text" className="mt-1 type-caption text-muted">
          Necessary cookies keep the site working. Optional ones, like saving a memorial draft on this
          device, run only if you allow them.
        </p>
        <p className="mt-1 type-caption">
          <Link href="/cookies" className={LINK}>Cookie Policy</Link>
          <span aria-hidden="true" className="text-muted"> · </span>
          <button
            type="button"
            onClick={openSettings}
            aria-haspopup="dialog"
            className={`py-1 font-medium text-ink underline underline-offset-4 decoration-ink/30 hover:decoration-ink rounded-sm ${FOCUS}`}
          >
            Cookie Settings
          </button>
        </p>
      </div>
      {/* One row whenever both fit (phones from 375px up), stacked on narrower screens. */}
      <div className="mt-3 sm:mt-4 lg:mt-0 flex flex-wrap gap-2 lg:flex-nowrap lg:shrink-0">
        <button type="button" onClick={() => choose(acceptAll)} className={`${BTN_PRIMARY} flex-auto lg:flex-none max-sm:px-4!`}>
          Accept All
        </button>
        <button type="button" onClick={() => choose(rejectAll)} className={`${BTN_SECONDARY} flex-auto lg:flex-none max-sm:px-4!`}>
          Reject Non-Essential
        </button>
      </div>
    </section>
  );
};
