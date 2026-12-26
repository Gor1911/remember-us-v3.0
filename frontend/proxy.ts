import { NextResponse, type NextRequest } from 'next/server';
import { API_BASE } from '@/app/lib/config';
import { buildCsp } from '@/app/lib/csp';

/**
 * Adds the Content-Security-Policy. Browsers only report violations in the console until
 * CSP_ENFORCE=true is set for the running container.
 */
export function proxy(request: NextRequest) {
  const name = process.env.CSP_ENFORCE === 'true' ? 'Content-Security-Policy' : 'Content-Security-Policy-Report-Only';
  const policy = buildCsp({
    nonce: Buffer.from(crypto.randomUUID()).toString('base64'),
    apiUrl: API_BASE,
    mediaHost: process.env.NEXT_PUBLIC_MEDIA_HOST,
    s3Host: process.env.NEXT_PUBLIC_S3_MEDIA_HOST,
    dev: process.env.NODE_ENV === 'development',
  });
  // Next.js reads the nonce from the request header and puts it on its own scripts. A policy sent
  // by the client is dropped, so nobody can choose the nonce.
  const headers = new Headers(request.headers);
  headers.delete('Content-Security-Policy');
  headers.delete('Content-Security-Policy-Report-Only');
  headers.set(name, policy);

  const response = NextResponse.next({ request: { headers } });
  response.headers.set(name, policy);
  return response;
}

export const config = {
  matcher: [
    {
      source: '/((?!api/|media/|images/|_next/static|_next/image|favicon.ico|robots.txt|sitemap.xml).*)',
      missing: [
        { type: 'header', key: 'next-router-prefetch' },
        { type: 'header', key: 'purpose', value: 'prefetch' },
      ],
    },
  ],
};
