const MEMORIAL_SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)+$/;

/**
 * False for addresses that cannot be a memorial: every slug the backend generates is lowercase
 * letters and digits in dash-separated groups (`generate_slug` in backend/apps/qr/utils.py).
 */
export const isMemorialSlug = (value: string): boolean => MEMORIAL_SLUG.test(value);
