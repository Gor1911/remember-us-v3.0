import type { Category } from '@/components/consent/consentModel';
import { DRAFT_STORAGE_KEY } from '@/components/memorial-form/draftStorageKey';

export interface CategoryInfo {
  title: string;
  description: string;
  /** Always on, cannot be switched off. */
  required?: boolean;
}

/** Copy for the settings dialog and the Cookie Policy page, in display order. */
export const CATEGORY_INFO: Record<Category, CategoryInfo> = {
  necessary: {
    title: 'Necessary',
    description:
      'Keep you signed in, protect your account and remember your cookie choice. The site cannot work without them, so they are always on.',
    required: true,
  },
  functional: {
    title: 'Functional',
    description:
      'Remember things you set or type, such as saving an unfinished memorial in this browser so you can come back to it.',
  },
  analytics: {
    title: 'Analytics',
    description:
      'Help us understand how visitors use the site so we can improve it. We do not use any analytics tools today.',
  },
  marketing: {
    title: 'Marketing',
    description:
      'Used to measure or personalise advertising. We do not use any marketing or advertising tools today.',
  },
};

/** What a category may leave in the browser. Cleared when the category is refused or withdrawn. */
export interface StorageFootprint {
  localStorage?: string[];
  /** Cookie names: exact strings or patterns (e.g. Google Analytics writes `_ga_<id>`). */
  cookies?: (string | RegExp)[];
}

/**
 * Storage registry. Every non-essential key a feature or third-party tag writes must be listed here,
 * under its category — that is what lets a withdrawal actually remove it.
 * Analytics and marketing hold the usual names of common tags so a future integration is covered.
 */
export const STORAGE_REGISTRY: Partial<Record<Category, StorageFootprint>> = {
  functional: { localStorage: [DRAFT_STORAGE_KEY] },
  analytics: { cookies: [/^_ga(_.*)?$/, '_gid', '_gat', /^_pk_/, /^_hj/] },
  marketing: { cookies: ['_fbp', '_fbc', '_gcl_au', /^_uet/, 'IDE', 'test_cookie'] },
};
