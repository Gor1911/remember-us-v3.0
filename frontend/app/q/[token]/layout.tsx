import type { Metadata } from 'next';
import { BRAND_NAME } from '@/components/brand';

export const metadata: Metadata = {
  title: { absolute: `Memorial — ${BRAND_NAME}` },
  robots: { index: false, follow: false, googleBot: { index: false, follow: false, noimageindex: true } },
  referrer: 'no-referrer',
};

export default function QrLayout({ children }: { children: React.ReactNode }) {
  return children;
}
