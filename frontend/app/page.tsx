import type { Metadata } from 'next';
import { Header } from '@/components/landing/Header';
import { HeroSection } from '@/components/landing/HeroSection';
import { Footer } from '@/components/landing/Footer';
import { CreateMemorialModal } from '@/components/landing/CreateMemorialModal';
import { ModalProvider } from '@/app/context/ModalContext';
import { LivingPortraitSection } from '@/components/landing/LivingPortraitSection';
import { CivilianSection } from '@/components/landing/CivilianSection';
import { FeaturesSection } from '@/components/landing/FeaturesSection';
import { QrSection } from '@/components/landing/QrSection';
import { HowItWorksSection } from '@/components/landing/HowItWorksSection';
import { FaqSection } from '@/components/landing/FaqSection';
import { AccountDeletedNotice } from '@/components/landing/AccountDeletedNotice';
import { PricingSection } from '@/components/pricing/PricingSection';
import { CtaBanner } from '@/components/landing/CtaBanner';
import { BRAND_NAME, BRAND_SLOGAN } from '@/components/brand';

const TITLE = `${BRAND_NAME} — ${BRAND_SLOGAN}`;

export const metadata: Metadata = {
  title: { absolute: TITLE },
  description:
    'A private digital memorial with a living animated portrait, biography timeline and photo gallery. Shared only through a personal QR code.',
  robots: { index: true, follow: true },
  alternates: { canonical: '/' },
  openGraph: {
    type: 'website',
    url: '/',
    siteName: BRAND_NAME,
    title: TITLE,
    description:
      'A private digital memorial with a living animated portrait, biography timeline and photo gallery. Shared only through a personal QR code.',
    images: [{ url: '/images/arlington.jpg', alt: BRAND_NAME }],
  },
  twitter: {
    card: 'summary_large_image',
    title: TITLE,
    description: 'A private digital memorial shared only through a personal QR code.',
    images: ['/images/arlington.jpg'],
  },
};

export default function LandingPage() {
  return (
    <ModalProvider>
      <Header overlay />
      <AccountDeletedNotice />
      <main id="main" className="bg-canvas">
        <HeroSection />
        <LivingPortraitSection />
        <CivilianSection />
        <FeaturesSection />
        <QrSection />
        <HowItWorksSection />
        <PricingSection />
        <FaqSection />
        <CtaBanner />
      </main>
      <Footer />
      <CreateMemorialModal />
    </ModalProvider>
  );
}
