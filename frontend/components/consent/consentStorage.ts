/**
 * Browser storage for the consent choice and clean-up of refused categories.
 * The choice lives in a first-party cookie (a Necessary item): it is readable by the server
 * if a future integration needs to gate server-side tags, and it expires on its own.
 */
import { STORAGE_REGISTRY } from '@/components/consent/consentCategories';
import {
  CONSENT_MAX_AGE_DAYS,
  parseConsent,
  serializeConsent,
  type Category,
  type ConsentState,
} from '@/components/consent/consentModel';

export const CONSENT_COOKIE = 'eol_consent';

const readCookie = (name: string): string | null => {
  const prefix = `${name}=`;
  for (const part of document.cookie.split('; ')) {
    if (part.startsWith(prefix)) {
      try {
        return decodeURIComponent(part.slice(prefix.length));
      } catch {
        return null;
      }
    }
  }
  return null;
};

const secureFlag = () => (window.location.protocol === 'https:' ? '; Secure' : '');

/** The raw stored value ('' when there is none). A stable string, usable as an external-store snapshot. */
export const readConsentCookie = (): string => readCookie(CONSENT_COOKIE) ?? '';

export const readConsent = (): ConsentState | null => {
  if (typeof document === 'undefined') return null;
  return parseConsent(readConsentCookie());
};

export const writeConsent = (state: ConsentState): void => {
  const maxAge = CONSENT_MAX_AGE_DAYS * 86_400;
  document.cookie =
    `${CONSENT_COOKIE}=${encodeURIComponent(serializeConsent(state))}; Path=/; Max-Age=${maxAge}; SameSite=Lax${secureFlag()}`;
};

/** Synchronous check for code outside React (e.g. a plain helper). Defaults to "no". */
export const hasConsent = (category: Category): boolean =>
  category === 'necessary' || readConsent()?.categories[category] === true;

/** The host and each parent domain a cookie may have been set on (a.b.example.com → …, .b.example.com, .example.com). */
const cookieDomains = (): (string | null)[] => {
  const parts = window.location.hostname.split('.');
  const domains: (string | null)[] = [null];
  if (parts.length < 2 || /^\d+$/.test(parts[parts.length - 1])) return domains; // localhost or an IP
  for (let i = 0; i < parts.length - 1; i += 1) domains.push(`.${parts.slice(i).join('.')}`);
  return domains;
};

const expireCookie = (name: string) => {
  for (const domain of cookieDomains()) {
    document.cookie = `${name}=; Path=/; Max-Age=0; SameSite=Lax${domain ? `; Domain=${domain}` : ''}${secureFlag()}`;
  }
};

/** Deletes everything the registry lists for the given categories from this browser. */
export const purgeCategories = (categories: Category[]): void => {
  if (categories.length === 0) return;
  const names = document.cookie
    .split('; ')
    .map((part) => part.split('=')[0])
    .filter(Boolean);
  for (const category of categories) {
    const footprint = STORAGE_REGISTRY[category];
    if (!footprint) continue;
    for (const key of footprint.localStorage ?? []) {
      try {
        window.localStorage.removeItem(key);
      } catch {
        // storage blocked: nothing was kept either
      }
    }
    for (const pattern of footprint.cookies ?? []) {
      for (const name of names) {
        if (typeof pattern === 'string' ? name === pattern : pattern.test(name)) expireCookie(name);
      }
    }
  }
};

/** A random UUID v4 for the consent log. `crypto.randomUUID` needs HTTPS, getRandomValues does not. */
export const newConsentId = (): string => {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
};
