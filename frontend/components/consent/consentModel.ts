/**
 * Cookie consent — pure model (no imports, no DOM), unit-tested by `npm test` (tests/consent.test.ts).
 *
 * To add a category: append it to CATEGORIES, then describe it in consentCategories.ts.
 * To force everyone to choose again (a material change of the Cookie Policy): bump POLICY_VERSION.
 */

export const CATEGORIES = ['necessary', 'functional', 'analytics', 'marketing'] as const;
export type Category = (typeof CATEGORIES)[number];
/** Categories the visitor can switch; `necessary` is always on. */
export type OptionalCategory = Exclude<Category, 'necessary'>;

/** Version of the Cookie Policy the stored choice was given for. A mismatch re-opens the banner. */
export const POLICY_VERSION = '2026-12-20';
/** A choice is asked again after this many days (EU regulators suggest re-asking within 6–13 months). */
export const CONSENT_MAX_AGE_DAYS = 365;

export type ConsentAction = 'accept_all' | 'reject_all' | 'custom';

export interface ConsentState {
  /** Random id of this browser's choice, sent with the server-side log; not linked to an account. */
  id: string;
  version: string;
  /** ISO time the choice was made. */
  timestamp: string;
  action: ConsentAction;
  categories: Record<Category, boolean>;
}

export type ConsentChoices = Partial<Record<OptionalCategory, boolean>>;

const isCategory = (key: string): key is Category => (CATEGORIES as readonly string[]).includes(key);

/** Every optional category off: the state before any consent and after "Reject". */
export const noneGranted = (): Record<Category, boolean> =>
  Object.fromEntries(CATEGORIES.map((c) => [c, c === 'necessary'])) as Record<Category, boolean>;

const build = (action: ConsentAction, categories: Record<Category, boolean>, id: string, now: Date): ConsentState => ({
  id,
  version: POLICY_VERSION,
  timestamp: now.toISOString(),
  action,
  categories: { ...categories, necessary: true },
});

export const acceptAll = (id: string, now = new Date()): ConsentState =>
  build('accept_all', Object.fromEntries(CATEGORIES.map((c) => [c, true])) as Record<Category, boolean>, id, now);

export const rejectAll = (id: string, now = new Date()): ConsentState => build('reject_all', noneGranted(), id, now);

/** A custom choice from the settings dialog. Anything not explicitly switched on stays off. */
export const fromChoices = (choices: ConsentChoices, id: string, now = new Date()): ConsentState => {
  const categories = noneGranted();
  for (const [key, value] of Object.entries(choices)) {
    if (isCategory(key) && key !== 'necessary') categories[key] = value === true;
  }
  return build('custom', categories, id, now);
};

export const serializeConsent = (state: ConsentState): string => JSON.stringify(state);

/**
 * Reads a stored choice. Returns null — so the visitor is asked again — when the value is missing or
 * malformed, was given for another policy version, or is older than CONSENT_MAX_AGE_DAYS.
 */
export const parseConsent = (raw: string | null | undefined, now = new Date()): ConsentState | null => {
  if (!raw) return null;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof data !== 'object' || data === null) return null;
  const d = data as Record<string, unknown>;
  if (d.version !== POLICY_VERSION) return null;
  if (typeof d.id !== 'string' || d.id.length === 0 || d.id.length > 64) return null;
  if (typeof d.timestamp !== 'string') return null;
  const time = Date.parse(d.timestamp);
  if (Number.isNaN(time)) return null;
  if (now.getTime() - time > CONSENT_MAX_AGE_DAYS * 86_400_000) return null;
  const action: ConsentAction =
    d.action === 'accept_all' || d.action === 'reject_all' ? d.action : 'custom';
  if (typeof d.categories !== 'object' || d.categories === null) return null;
  const stored = d.categories as Record<string, unknown>;
  const categories = noneGranted();
  for (const c of CATEGORIES) {
    if (c !== 'necessary') categories[c] = stored[c] === true;
  }
  return { id: d.id, version: POLICY_VERSION, timestamp: d.timestamp, action, categories };
};

/** Categories that were granted before and are not any more: their storage must be cleared. */
export const revokedCategories = (prev: ConsentState | null, next: ConsentState): Category[] =>
  CATEGORIES.filter((c) => c !== 'necessary' && next.categories[c] !== true && (prev?.categories[c] ?? false));

/** Categories that are not granted in `state` (all optional ones when there is no choice yet). */
export const deniedCategories = (state: ConsentState | null): Category[] =>
  CATEGORIES.filter((c) => c !== 'necessary' && state?.categories[c] !== true);
