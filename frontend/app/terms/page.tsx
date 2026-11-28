import type { Metadata } from 'next';
import { LegalPage } from '@/components/legal/LegalPage';
import { DRAFT_NOTICE } from '@/components/legal/legalTypes';
import { TERMS_SECTIONS } from '@/components/legal/termsContent';

export const metadata: Metadata = { title: 'Terms of Service' };

export default function TermsPage() {
  return <LegalPage doc={{ title: 'Terms of Service', sections: TERMS_SECTIONS }} notice={DRAFT_NOTICE} />;
}
