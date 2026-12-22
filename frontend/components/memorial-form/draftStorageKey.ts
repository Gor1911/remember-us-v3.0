/** localStorage key of the memorial draft autosave (a Functional item in the consent registry). */
export const DRAFT_STORAGE_KEY = 'remember-us:memorial-draft:v1';

/**
 * Forget the saved memorial draft. Called on sign-out and account deletion: the draft holds
 * another person's words about someone who has died and must not outlive the session that
 * wrote it on a shared computer.
 */
export function clearMemorialDraft(): void {
  try {
    window.localStorage.removeItem(DRAFT_STORAGE_KEY);
  } catch {
    // Storage blocked (private mode): nothing was stored.
  }
}
