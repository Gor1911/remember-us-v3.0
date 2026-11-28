import type { Metadata } from 'next';
import { ExampleMemorialPage } from '@/components/example/ExampleMemorialPage';
import { CIVILIAN_EXAMPLE_VIEW } from '@/components/example/civilianData';

const DESCRIPTION =
  'A demonstration civilian memorial: a living animated portrait, life story, timeline and family photos. Sample content for illustration.';

export const metadata: Metadata = {
  title: 'Example Memorial — Civilian',
  description: DESCRIPTION,
  robots: { index: true, follow: true },
  alternates: { canonical: '/example/civilian' },
  openGraph: {
    type: 'website',
    url: '/example/civilian',
    title: 'Example Memorial — Remember US',
    description: DESCRIPTION,
    images: [{ url: '/images/example-civilian.jpg' }],
  },
  twitter: { card: 'summary_large_image', title: 'Example Memorial — Remember US', description: DESCRIPTION },
};

export default function CivilianExamplePage() {
  return (
    <ExampleMemorialPage view={CIVILIAN_EXAMPLE_VIEW} other={{ href: '/example', label: 'See a veteran’s memorial' }} />
  );
}
