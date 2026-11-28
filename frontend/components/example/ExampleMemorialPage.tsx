'use client';

import Link from 'next/link';
import { ModalProvider } from '@/app/context/ModalContext';
import { Header } from '@/components/landing/Header';
import { Footer } from '@/components/landing/Footer';
import { CreateMemorialModal } from '@/components/landing/CreateMemorialModal';
import { MemorialProfile } from '@/components/memorial/profile/MemorialProfile';
import type { MemorialView } from '@/components/memorial/profile/types';
import { ExampleCta } from '@/components/example/ExampleCta';
import { LINK } from '@/components/ui/styles';

interface ExampleMemorialPageProps {
  view: MemorialView;
  /** The other demonstration memorial, linked from the sample-content note. */
  other: { href: string; label: string };
}

/** Public example — rendered by exactly the same components as a family's real memorial page. */
export function ExampleMemorialPage({ view, other }: ExampleMemorialPageProps) {
  return (
    <ModalProvider>
      <div className="min-h-screen bg-white text-ink">
        <Header />
        <div role="note" className="pt-16 bg-sand">
          <p className="content-1000 py-3 text-center type-caption text-ink">
            <span className="font-medium">Demonstration memorial</span> — the person, story and photographs are
            sample content for illustration.{' '}
            <Link href={other.href} className={LINK}>
              {other.label}
            </Link>
          </p>
        </div>
        <main id="main">
          <MemorialProfile view={view} />
          <ExampleCta />
        </main>
        <Footer />
      </div>
      <CreateMemorialModal />
    </ModalProvider>
  );
}
