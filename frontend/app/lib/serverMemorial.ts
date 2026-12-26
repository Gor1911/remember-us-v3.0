// Server-only: imported by server components and generateMetadata, never by client code.
import { cache } from 'react';
import { headers } from 'next/headers';
import { API_BASE } from '@/app/lib/config';
import type { ApiResponse, MemorialPageDetail } from '@/app/lib/types';

/** In production the frontend asks nginx inside the Docker network (see infra/nginx/nginx.conf). */
const SERVER_API_BASE = process.env.INTERNAL_API_URL || API_BASE;

export interface GuestMemorial {
  /** Null when guests may not see this page, or when the API gave no answer. */
  memorial: MemorialPageDetail | null;
  /** True when the API gave no answer (rate limit, server error, network). */
  unavailable: boolean;
}

/**
 * The guest version of a memorial, fetched on the server without credentials.
 * `cache` makes the layout's metadata and the page share one API request per render.
 */
export const getGuestMemorial = cache(async (slug: string): Promise<GuestMemorial> => {
  // The visitor's address goes along, so the API limits each visitor and not this server.
  const forwardedFor = (await headers()).get('x-forwarded-for');
  try {
    const res = await fetch(`${SERVER_API_BASE}/pages/${encodeURIComponent(slug)}/`, {
      cache: 'no-store',
      headers: { Accept: 'application/json', ...(forwardedFor && { 'X-Forwarded-For': forwardedFor }) },
    });
    if (res.status === 404) return { memorial: null, unavailable: false };
    if (!res.ok) return { memorial: null, unavailable: true };
    const json = (await res.json()) as ApiResponse<MemorialPageDetail>;
    return { memorial: json.success ? json.data : null, unavailable: false };
  } catch {
    return { memorial: null, unavailable: true };
  }
});
