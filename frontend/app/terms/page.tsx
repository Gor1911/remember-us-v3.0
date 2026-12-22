import type { Metadata } from 'next';
import { LegalPage } from '@/components/legal/LegalPage';
import { TERMS_OF_SERVICE } from '@/components/legal/termsContent';

export const metadata: Metadata = { title: 'Terms of Service' };

const doc = {
  ...TERMS_OF_SERVICE,
  related: [
    { label: 'Privacy Policy', href: '/privacy' },
    { label: 'Cookie Policy', href: '/cookies' },
  ],
};

export default function TermsPage() {
  return (
    <LegalPage
      doc={doc}
      notice="Contact details and the DMCA designated agent (sections 15.3 and 28) are still being finalised."
    />
  );
}
