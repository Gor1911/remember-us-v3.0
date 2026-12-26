import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { isMemorialSlug } from '@/app/lib/memorialSlug';
import { getGuestMemorial } from '@/app/lib/serverMemorial';
import { BRAND_NAME } from '@/components/brand';

interface LayoutProps {
  children: React.ReactNode;
  params: Promise<{ hash: string }>;
}

const ROBOTS = { index: false, follow: false, googleBot: { index: false, follow: false, noimageindex: true } } as const;

// Generic previews: link unfurlers must never reveal the person's name or photo.
const GENERIC_SOCIAL = {
  openGraph: {
    type: 'website' as const,
    title: `A private memorial — ${BRAND_NAME}`,
    description: 'A private memorial shared with family and friends.',
  },
  twitter: {
    card: 'summary' as const,
    title: `A private memorial — ${BRAND_NAME}`,
    description: 'A private memorial shared with family and friends.',
  },
};

export async function generateMetadata({ params }: LayoutProps): Promise<Metadata> {
  const { hash } = await params;
  if (!isMemorialSlug(hash)) return { title: 'Page not found', robots: ROBOTS };
  // Same request as the page body (deduplicated by `cache`).
  const { memorial } = await getGuestMemorial(hash);
  if (memorial) {
    const name = [memorial.first_name, memorial.last_name].filter(Boolean).join(' ') || memorial.full_name;
    if (name) return { title: `In memory of ${name}`, robots: ROBOTS, ...GENERIC_SOCIAL };
  }
  return { title: 'Memorial', robots: ROBOTS, ...GENERIC_SOCIAL };
}

/**
 * Unknown addresses such as /about fall into this route. They are answered here, above the
 * loading boundary: once streaming has started, the status can no longer become a real 404.
 * A well-formed slug always goes on to the page, because its owner may be signed in.
 */
export default async function MemorialLayout({ children, params }: LayoutProps) {
  const { hash } = await params;
  if (!isMemorialSlug(hash)) notFound();
  return children;
}
