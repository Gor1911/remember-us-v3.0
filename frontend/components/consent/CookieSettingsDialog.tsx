'use client';

import { useState } from 'react';
import Link from 'next/link';
import { DialogShell } from '@/components/dashboard/DialogShell';
import { useConsent } from '@/components/consent/ConsentProvider';
import { CATEGORY_INFO } from '@/components/consent/consentCategories';
import { CATEGORIES, type ConsentChoices, type OptionalCategory } from '@/components/consent/consentModel';
import { ConsentSwitch } from '@/components/consent/ConsentSwitch';
import { BTN_PRIMARY, BTN_SECONDARY, LINK } from '@/components/ui/styles';

const OPTIONAL = CATEGORIES.filter((c): c is OptionalCategory => c !== 'necessary');

/**
 * Per-category choice. Optional categories start off (never pre-ticked) unless the visitor
 * allowed them before; Necessary is shown as always on.
 */
export const CookieSettingsDialog = () => {
  const { consent, save, acceptAll, rejectAll, closeSettings } = useConsent();
  const [choices, setChoices] = useState<ConsentChoices>(() =>
    Object.fromEntries(OPTIONAL.map((c) => [c, consent?.categories[c] === true])),
  );

  return (
    <DialogShell
      title="Cookie settings"
      titleId="cookie-settings-title"
      describedBy="cookie-settings-intro"
      onClose={closeSettings}
    >
      <p id="cookie-settings-intro" className="type-body text-muted">
        Choose which cookies we may use. You can change your mind at any time from{' '}
        &ldquo;Cookie settings&rdquo; at the bottom of every page.{' '}
        <Link href="/cookies" className={LINK} onClick={closeSettings}>Cookie Policy</Link>
      </p>

      <ul className="flex flex-col gap-3 list-none">
        {CATEGORIES.map((category) => {
          const info = CATEGORY_INFO[category];
          const titleId = `cookie-cat-${category}`;
          const descId = `${titleId}-desc`;
          const checked = info.required ? true : choices[category as OptionalCategory] === true;
          return (
            <li key={category} className="bg-soft rounded-tile p-5 flex items-start gap-4">
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <h3 id={titleId} className="type-action font-display font-medium">{info.title}</h3>
                  {info.required && (
                    <span className="type-utility font-medium text-bronze-deep">Always on</span>
                  )}
                </div>
                <p id={descId} className="mt-1 type-caption text-muted">{info.description}</p>
              </div>
              <ConsentSwitch
                checked={checked}
                disabled={info.required}
                labelledBy={titleId}
                describedBy={descId}
                onChange={(on) => setChoices((prev) => ({ ...prev, [category]: on }))}
              />
            </li>
          );
        })}
      </ul>

      <div className="flex flex-col sm:flex-row sm:flex-wrap gap-2 pt-1">
        <button type="button" onClick={() => save(choices)} className={`${BTN_PRIMARY} w-full sm:w-auto`}>
          Save Preferences
        </button>
        <button type="button" onClick={acceptAll} className={`${BTN_SECONDARY} w-full sm:w-auto`}>
          Accept All
        </button>
        <button type="button" onClick={rejectAll} className={`${BTN_SECONDARY} w-full sm:w-auto`}>
          Reject All
        </button>
      </div>
    </DialogShell>
  );
};
