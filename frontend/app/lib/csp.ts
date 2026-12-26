/** Content-Security-Policy of the site's pages. Built per request in proxy.ts. */

export interface CspOptions {
  /** One-time value: only scripts that carry it (Next.js adds it) and what they load may run. */
  nonce: string;
  /** Base URL of the API; it may live on another origin in development. */
  apiUrl: string;
  /** Public host of /media/ files, without a scheme. */
  mediaHost?: string;
  /** Bucket host of presigned media links, without a scheme. */
  s3Host?: string;
  dev?: boolean;
}

export function buildCsp({ nonce, apiUrl, mediaHost, s3Host, dev = false }: CspOptions): string {
  const api = new URL(apiUrl).origin;
  const media = [api, mediaHost && `https://${mediaHost}`, s3Host && `https://${s3Host}`].filter(Boolean).join(' ');
  return [
    "default-src 'self'",
    // React needs eval in development only, for its error overlay
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ''}`,
    // style="…" attributes (React, GSAP) cannot carry a nonce
    "style-src 'self' 'unsafe-inline'",
    // blob: previews of files chosen in the memorial form
    `img-src 'self' blob: data: ${media}`,
    `media-src 'self' blob: ${media}`,
    `connect-src 'self' ${api}${dev ? ' ws:' : ''}`,
    "font-src 'self'",
    "object-src 'none'",
    "frame-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ');
}
