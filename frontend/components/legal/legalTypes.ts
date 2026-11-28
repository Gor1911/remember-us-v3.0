/** One piece of a legal section's body, rendered in order. */
export type LegalBlock =
  | { kind: 'p'; text: string }
  | { kind: 'h3'; text: string }
  | { kind: 'ul' | 'ol'; items: string[] };

export interface LegalSection {
  id: string;
  title: string;
  /** Final text. When absent, the page shows `summary` plus the counsel placeholder. */
  body?: LegalBlock[];
  summary?: string;
}

export interface LegalDocument {
  title: string;
  effectiveDate?: string;
  lastUpdated?: string;
  sections: LegalSection[];
  /** Closing paragraphs after the numbered sections (e.g. an "Important notice"). */
  closingNote?: string[];
}

export const PLACEHOLDER_BODY = '[Placeholder — this section will be provided by legal counsel.]';

export const DRAFT_NOTICE =
  'Draft — placeholder text. This document has not been reviewed by legal counsel and is not yet in effect.';
