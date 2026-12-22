import type { Metadata } from 'next';
import { CookieSettingsButton } from '@/components/consent/CookieSettingsButton';
import { LegalPage } from '@/components/legal/LegalPage';
import { COOKIE_POLICY } from '@/components/legal/cookieContent';
import { BTN_PRIMARY, TILE } from '@/components/ui/styles';

export const metadata: Metadata = { title: 'Cookie Policy' };

export default function CookiesPage() {
  return (
    <LegalPage
      doc={COOKIE_POLICY}
      notice="Draft — this policy is pending legal review."
      actions={
        <div className={`${TILE} flex flex-col sm:flex-row sm:items-center justify-between gap-4`}>
          <p className="type-body text-muted">Change which cookies we may use, or withdraw your consent.</p>
          <CookieSettingsButton className={`${BTN_PRIMARY} self-start sm:self-auto`} />
        </div>
      }
    />
  );
}
