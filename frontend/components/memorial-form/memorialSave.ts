import { media } from '@/app/lib/api';
import type { CreatePagePayload, UpdatePagePayload } from '@/app/lib/types';
import { lifePayload, type FormState, type PhotoEntry } from './formTypes';

function uploadImage(slug: string, file: File, isPortrait: boolean, caption = '') {
  const fd = new FormData();
  fd.append('file', file);
  if (isPortrait) fd.append('is_primary_portrait', 'true');
  if (caption) fd.append('caption', caption);
  return media.upload(slug, fd);
}

/** Text fields shared by create and update, trimmed; military fields only for military pages. */
function contentPayload(form: FormState): UpdatePagePayload {
  const military = form.page_type === 'military';
  return {
    first_name: form.first_name.trim(),
    last_name: form.last_name.trim(),
    biography: form.biography.trim(),
    birth_date: form.birth_date || undefined,
    death_date: form.death_date || undefined,
    military_rank: military ? form.military_rank.trim() : undefined,
    military_branch: military ? form.military_branch.trim() : undefined,
    service_start: military ? form.service_start || undefined : undefined,
    service_end: military ? form.service_end || undefined : undefined,
    ...lifePayload(form),
  };
}

export const createPayload = (form: FormState): CreatePagePayload => ({
  page_type: form.page_type,
  ...contentPayload(form),
} as CreatePagePayload);

/**
 * Edit payload: dates the family cleared are sent as null so they are removed, not kept.
 * (`undefined` would leave the stored value untouched.)
 */
export const updatePayload = (form: FormState) => {
  const p = contentPayload(form) as Record<string, unknown>;
  for (const k of ['birth_date', 'death_date', 'service_start', 'service_end'] as const) {
    if (p[k] === undefined && (form.page_type === 'military' || k === 'birth_date' || k === 'death_date')) p[k] = null;
  }
  return p as UpdatePagePayload;
};

const captionOf = (p: PhotoEntry) => (p.caption ?? '').trim();

/** Stored photos whose caption was added, changed or cleared. */
export const changedCaptions = (photos: PhotoEntry[]): { id: string; caption: string }[] =>
  photos.flatMap((p) =>
    p.id && captionOf(p) !== (p.savedCaption ?? '') ? [{ id: p.id, caption: captionOf(p) }] : []);

interface MediaPlan {
  slug: string;
  portrait: PhotoEntry | null;
  photos: PhotoEntry[];
  removedIds: string[];
  onStatus: (s: string) => void;
}

export interface MediaResult {
  /** Problems in plain words (empty when everything was saved). */
  problems: string[];
  /** Server ids of the photos uploaded now, by local preview URL. */
  uploadedIds: Map<string, string>;
}

/**
 * Applies photo changes after the text is saved: removals first, then the main photo (so the cover
 * is in place even if a gallery upload fails), then new gallery photos, then captions of stored ones.
 */
export async function syncMedia({ slug, portrait, photos, removedIds, onStatus }: MediaPlan): Promise<MediaResult> {
  const problems: string[] = [];
  const uploadedIds = new Map<string, string>();

  for (const id of removedIds) {
    const res = await media.delete(slug, id);
    if (!res.success) problems.push('A photo you removed could not be deleted — try removing it again.');
  }

  if (portrait?.file) {
    onStatus('Uploading the main photo…');
    const up = await uploadImage(slug, portrait.file, true);
    if (up.success) uploadedIds.set(portrait.preview, up.data.id);
    else problems.push(`The main photo didn’t upload (${up.error}).`);
  }

  const fresh = photos.filter((p) => p.file);
  let failed = 0;
  for (let i = 0; i < fresh.length; i++) {
    onStatus(`Uploading photo ${i + 1} of ${fresh.length}…`);
    const up = await uploadImage(slug, fresh[i].file as File, false, captionOf(fresh[i]));
    if (up.success) uploadedIds.set(fresh[i].preview, up.data.id);
    else failed += 1;
  }
  if (failed > 0) problems.push(`${failed} photo${failed > 1 ? 's' : ''} didn’t upload.`);
  if (problems.length > 0) problems.push('You can add them again from “Edit” on your dashboard.');

  let captionsFailed = 0;
  for (const { id, caption } of changedCaptions(photos)) {
    onStatus('Saving captions…');
    const res = await media.setCaption(slug, id, caption);
    if (!res.success) captionsFailed += 1;
  }
  if (captionsFailed > 0) {
    problems.push(`${captionsFailed} caption${captionsFailed > 1 ? 's' : ''} didn’t save. Open “Edit” on your dashboard to try again.`);
  }
  return { problems, uploadedIds };
}
