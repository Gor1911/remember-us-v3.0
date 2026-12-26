// Cookie Policy — written from what the site actually stores (Dec 2026); approved by the owner on 2026-12-22.
// Keep the inventory in sync with components/consent/consentCategories.ts (STORAGE_REGISTRY) and
// bump POLICY_VERSION in consentModel.ts when a change here is material, so visitors are asked again.
import { BRAND_NAME } from '@/components/brand';
import { CATEGORY_INFO } from '@/components/consent/consentCategories';
import { CONSENT_MAX_AGE_DAYS, POLICY_VERSION } from '@/components/consent/consentModel';
import { CONSENT_COOKIE } from '@/components/consent/consentStorage';
import { DRAFT_STORAGE_KEY } from '@/components/memorial-form/draftStorageKey';
import type { LegalDocument } from '@/components/legal/legalTypes';

const consentMonths = Math.round(CONSENT_MAX_AGE_DAYS / 30.4);

export const COOKIE_POLICY: LegalDocument = {
  title: 'Cookie Policy',
  effectiveDate: 'Upon publication',
  lastUpdated: 'December 20, 2026',
  related: [
    { label: 'Privacy Policy', href: '/privacy' },
    { label: 'Terms of Service', href: '/terms' },
  ],
  sections: [
    {
      id: 'what',
      title: 'What cookies are',
      body: [
        { kind: 'p', text: 'Cookies are small text files that a website stores in your browser. Similar technologies, such as your browser’s local storage, work in the same way. In this policy, “cookies” covers all of them.' },
        { kind: 'p', text: `This policy explains which cookies ${BRAND_NAME} uses, why, for how long, and how you can change your choice at any time.` },
      ],
    },
    {
      id: 'how',
      title: 'How we use cookies',
      body: [
        { kind: 'p', text: 'We use only the cookies needed to run the site, plus optional ones you choose to allow.' },
        { kind: 'ul', items: [
          'Necessary cookies are always on, because the site cannot work without them.',
          'Optional cookies (Functional, Analytics and Marketing) are off until you allow them. Nothing optional is stored, and no optional script is loaded, before you make a choice.',
          'Refusing optional cookies is as easy as accepting them, and refusing does not limit access to memorials or to your account.',
          'We do not use analytics, advertising or social media tracking tools today.',
        ] },
      ],
    },
    {
      id: 'categories',
      title: 'Cookie categories',
      body: [
        { kind: 'h3', text: `${CATEGORY_INFO.necessary.title} (always on)` },
        { kind: 'p', text: CATEGORY_INFO.necessary.description },
        { kind: 'h3', text: CATEGORY_INFO.functional.title },
        { kind: 'p', text: CATEGORY_INFO.functional.description },
        { kind: 'h3', text: CATEGORY_INFO.analytics.title },
        { kind: 'p', text: CATEGORY_INFO.analytics.description },
        { kind: 'h3', text: CATEGORY_INFO.marketing.title },
        { kind: 'p', text: CATEGORY_INFO.marketing.description },
      ],
    },
    {
      id: 'inventory',
      title: 'What we store',
      body: [
        { kind: 'h3', text: CONSENT_COOKIE },
        { kind: 'ul', items: [
          'Type: first-party cookie. Category: Necessary.',
          'Purpose: remembers your cookie choice, the version of this policy it was given for, and when you made it.',
          `Duration: ${consentMonths} months, after which we ask again.`,
        ] },
        { kind: 'h3', text: 'eol_refresh' },
        { kind: 'ul', items: [
          'Type: first-party cookie. Category: Necessary.',
          'Purpose: keeps you signed in to your account. It is set only when you sign in, and scripts on the page cannot read it.',
          'Duration: 30 days after your last visit. It is deleted when you sign out.',
        ] },
        { kind: 'h3', text: 'eol:signed-in' },
        { kind: 'ul', items: [
          'Type: local storage. Category: Necessary.',
          'Purpose: remembers that this browser is signed in, so the site knows whether to restore your session. It holds no personal data.',
          'Duration: until you sign out or your session ends.',
        ] },
        { kind: 'h3', text: DRAFT_STORAGE_KEY },
        { kind: 'ul', items: [
          'Type: local storage. Category: Functional.',
          'Purpose: keeps the text of a memorial you are creating on this device, so a refresh or a closed tab does not lose it. Photos are not kept.',
          'Duration: until the memorial is saved, you choose “Start over”, or 30 days pass. It is deleted at once if you withdraw Functional consent.',
        ] },
        { kind: 'h3', text: 'sessionid, csrftoken' },
        { kind: 'ul', items: [
          'Type: first-party cookies. Category: Necessary.',
          'Purpose: set only for our staff when they sign in to the administration area, to keep that session secure. Visitors and memorial owners do not receive them.',
          'Duration: the session cookie lasts up to 2 weeks; the security token up to 1 year.',
        ] },
      ],
    },
    {
      id: 'third-parties',
      title: 'Third-party services',
      body: [
        { kind: 'p', text: 'We do not place third-party analytics, advertising or social media cookies.' },
        { kind: 'p', text: 'When you pay for a memorial, you are taken to the secure checkout page of our payment processor, Stripe. Stripe may set its own cookies on its own website, under its own privacy and cookie policies, to process the payment and prevent fraud. We do not control those cookies.' },
        { kind: 'p', text: 'Our fonts and images are served from our own servers, so viewing the site does not send requests to font or image services.' },
      ],
    },
    {
      id: 'choices',
      title: 'Changing or withdrawing your choice',
      body: [
        { kind: 'p', text: 'You can change your choice or withdraw your consent at any time with the “Cookie settings” link at the bottom of every page, or the button on this page.' },
        { kind: 'p', text: 'When you withdraw consent for a category, we stop using it and delete what it stored in your browser. If an optional third-party script had already been loaded, the page reloads so that it stops running.' },
        { kind: 'p', text: 'You can also delete or block cookies in your browser settings. Blocking necessary cookies may stop sign-in and other parts of the site from working.' },
      ],
    },
    {
      id: 'records',
      title: 'Records of your choice',
      body: [
        { kind: 'p', text: 'To be able to show that consent was given, we keep an anonymous record of each choice: a random identifier created in your browser, the categories chosen, the policy version, the time and your browser type. The record does not include your name, email address, account or IP address.' },
      ],
    },
    {
      id: 'changes',
      title: 'Changes to this policy',
      body: [
        { kind: 'p', text: `We will update this policy when the cookies we use change. When a change is material, we update the policy version (currently ${POLICY_VERSION}) and ask for your choice again.` },
      ],
    },
    {
      id: 'contact',
      title: 'Contact',
      body: [
        { kind: 'p', text: 'For questions about this policy or about your personal information, please contact:' },
        { kind: 'p', text: 'Privacy Contact Email: [INSERT FUNCTIONAL PRIVACY EMAIL]' },
        { kind: 'p', text: `For privacy requests, please use the subject line: PRIVACY REQUEST — ${BRAND_NAME.toUpperCase()}` },
      ],
    },
  ],
};
