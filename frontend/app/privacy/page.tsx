import type { Metadata } from 'next';
import { LegalPage } from '@/components/legal/LegalPage';
import { PRIVACY_POLICY } from '@/components/legal/privacyContent';

export const metadata: Metadata = { title: 'Privacy Policy' };

const doc = {
  ...PRIVACY_POLICY,
  related: [
    { label: 'Cookie Policy', href: '/cookies' },
    { label: 'Terms of Service', href: '/terms' },
  ],
};

export default function PrivacyPage() {
  return <LegalPage doc={doc} notice="Contact details in section 23 are still being finalised." />;
}
