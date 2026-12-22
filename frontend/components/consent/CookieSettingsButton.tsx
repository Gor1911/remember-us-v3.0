'use client';

import { useConsent } from '@/components/consent/ConsentProvider';

interface CookieSettingsButtonProps {
  className?: string;
  children?: React.ReactNode;
}

/** Re-opens the cookie settings from anywhere (footer, memorial footer, Cookie Policy). */
export const CookieSettingsButton = ({ className, children = 'Cookie settings' }: CookieSettingsButtonProps) => {
  const { openSettings } = useConsent();
  return (
    <button type="button" onClick={openSettings} aria-haspopup="dialog" className={className}>
      {children}
    </button>
  );
};
