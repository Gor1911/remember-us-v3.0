import type { Metadata } from 'next';
import Link from 'next/link';
import { CARD, LINK } from '@/components/ui/styles';
import { BookIcon } from '@/components/ui/icons';
import { BRAND_NAME } from '@/components/brand';

export const metadata: Metadata = {
  title: 'Page not found',
  robots: { index: false, follow: false },
};

export default function NotFound() {
  return (
    <main id="main" className="min-h-screen bg-canvas text-ink flex items-center justify-center px-4 py-24">
      <div className={`${CARD} md:p-10 w-full max-w-[480px] text-center flex flex-col items-center`}>
        <span className="grid place-items-center w-14 h-14 rounded-full bg-soft mb-6" aria-hidden="true">
          <BookIcon className="w-7 h-7 text-bronze" />
        </span>
        <h1 className="type-card-heading text-balance">This page doesn’t exist</h1>
        <p className="type-body text-muted mt-3 max-w-[360px] text-pretty">
          The address may be mistyped. If you were opening a memorial, scan its QR code again or ask the
          family for the current link.
        </p>
        <Link href="/" className={`type-caption mt-8 ${LINK}`}>Go to {BRAND_NAME}</Link>
      </div>
    </main>
  );
}
