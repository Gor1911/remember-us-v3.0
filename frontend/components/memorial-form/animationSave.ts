import { animationSource } from '@/app/lib/api';
import type { AnimationSource } from '@/app/lib/types';
import type { PhotoEntry } from './formTypes';
import type { AnimationChoice } from './useAnimationChoice';

interface SaveChoice {
  slug: string;
  choice: AnimationChoice;
  /** The photo the choice points at (see resolveChoice). */
  target: PhotoEntry | null;
  /** What the server has now (edit flow); null for a new memorial. */
  stored: AnimationSource | null;
  /** Server ids of photos uploaded in this save, by local preview URL. */
  uploadedIds: Map<string, string>;
}

/**
 * Sends the Living Portrait choice after the photos are saved. Nothing is sent when the server
 * already has it (the main photo is the default). Returns a problem in plain words, or null.
 */
export async function saveAnimationChoice({ slug, choice, target, stored, uploadedIds }: SaveChoice): Promise<string | null> {
  let res;
  if (choice.kind === 'main') {
    if (!stored || stored.media_type === 'portrait') return null;
    res = await animationSource.reset(slug);
  } else if (!target) {
    return null;
  } else if (target.file && choice.kind === 'upload') {
    res = await animationSource.upload(slug, target.file);
  } else {
    const id = target.id ?? uploadedIds.get(target.preview);
    if (!id) return 'The photo for the living portrait didn’t upload. Choose it again from “Edit” on your dashboard.';
    if (stored?.id === id) return null;
    res = await animationSource.choose(slug, id);
  }
  return res.success
    ? null
    : `The photo for the living portrait wasn’t saved (${res.error}). Choose it again from “Edit” on your dashboard.`;
}
