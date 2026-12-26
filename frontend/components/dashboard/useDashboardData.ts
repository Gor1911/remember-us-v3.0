'use client';

import { useCallback, useEffect, useState } from 'react';
import { pages } from '@/app/lib/api';
import type { ApiResponse, MemorialPageListItem } from '@/app/lib/types';

/**
 * Content version of each memorial when it first appeared in the queue. It survives a visit to the
 * preview and back, so an edit made after the admin looked at the memorial is never approved unseen.
 */
const reviewed = new Map<string, number>();

function rememberVersions(queue: MemorialPageListItem[]) {
  const waiting = new Set(queue.map((p) => p.id));
  for (const id of reviewed.keys()) if (!waiting.has(id)) reviewed.delete(id);
  for (const p of queue) if (!reviewed.has(p.id)) reviewed.set(p.id, p.content_version ?? 0);
}

/** Loads the memorial list (and moderation queue for admins) plus workflow actions. */
export function useDashboardData(enabled: boolean, isAdmin: boolean) {
  const [memorials, setMemorials]     = useState<MemorialPageListItem[]>([]);
  const [queue, setQueue]             = useState<MemorialPageListItem[]>([]);
  const [fetching, setFetching]       = useState(true);
  const [error, setError]             = useState('');
  const [actionError, setActionError] = useState('');
  const [busySlug, setBusySlug]       = useState<string | null>(null);

  const load = useCallback(async () => {
    const [list, mod] = await Promise.all([
      pages.list(),
      isAdmin ? pages.moderationList() : Promise.resolve(null),
    ]);
    if (list.success) { setMemorials(list.data); setError(''); } else setError(list.error);
    if (mod?.success) { rememberVersions(mod.data); setQueue(mod.data); }
    else if (mod) setError(mod.error);
    setFetching(false);
  }, [isAdmin]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount
    if (enabled) void load();
  }, [enabled, load]);

  const run = useCallback(async <T,>(slug: string, call: () => Promise<ApiResponse<T>>) => {
    setBusySlug(slug);
    setActionError('');
    const res = await call();
    if (res.success) await load();
    else setActionError(res.error);
    setBusySlug(null);
    return res;
  }, [load]);

  const approve = useCallback(async (page: MemorialPageListItem) => {
    const res = await run(page.slug, () => pages.approve(page.slug, reviewed.get(page.id) ?? 0));
    if (!res.success && res.code === 'CONTENT_CHANGED') {
      reviewed.delete(page.id); // the next look counts from the newer version
      await load();
    }
  }, [run, load]);

  return {
    memorials, queue, fetching, error, actionError, busySlug, refresh: load,
    submit:  (slug: string) => run(slug, () => pages.submit(slug)),
    approve,
    reject:  async (slug: string, note: string) =>
      (await run(slug, () => pages.reject(slug, note || undefined))).success,
  };
}
