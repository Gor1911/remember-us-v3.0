'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import type { AnimationSource, MemorialPageDetail, PortraitStatus } from '@/app/lib/types';
import type { PhotoEntry } from './formTypes';

/**
 * Which photo the Living Portrait is made from: the main photo, one of the gallery photos
 * (by `entryKey`), or a photo added only for the portrait.
 */
export type AnimationChoice = { kind: 'main' } | { kind: 'gallery'; key: string } | { kind: 'upload' };

/** Stable key of a form photo: its server id once stored, else its local preview URL. */
export const entryKey = (e: PhotoEntry): string => e.id ?? e.preview;

/** Statuses in which the owner may still change the photo (mirrors the backend). */
const EDITABLE: readonly PortraitStatus[] = ['none', 'pending'];

/** The form photo a choice points at, or null when it has none (e.g. no main photo yet). */
export function resolveChoice(
  choice: AnimationChoice, portrait: PhotoEntry | null, photos: PhotoEntry[], upload: PhotoEntry | null,
): PhotoEntry | null {
  if (choice.kind === 'main') return portrait;
  if (choice.kind === 'gallery') return photos.find((p) => entryKey(p) === choice.key) ?? null;
  return upload;
}

/** Edit flow: does the choice differ from the photo the server has? */
export function choiceChanged(
  choice: AnimationChoice, target: PhotoEntry | null, stored: AnimationSource | null,
): boolean {
  if (choice.kind === 'main') return !!stored && stored.media_type !== 'portrait';
  return !target?.id || target.id !== stored?.id;
}

const revoke = (p: PhotoEntry | null) => {
  if (p?.file) URL.revokeObjectURL(p.preview);
};

/** State of the Living portrait step: the choice, a photo added for it, consent, edit lock. */
export function useAnimationChoice() {
  const [choice, setChoice] = useState<AnimationChoice>({ kind: 'main' });
  const [upload, setUploadState] = useState<PhotoEntry | null>(null);
  const [consent, setConsent] = useState(false);
  /** Edit flow: what the server has now, and whether the owner may still change it. */
  const [stored, setStored] = useState<AnimationSource | null>(null);
  const [locked, setLocked] = useState(false);
  const [status, setStatus] = useState<PortraitStatus>('none');
  const [videoUrl, setVideoUrl] = useState<string | null>(null);

  const uploadRef = useRef(upload);
  useEffect(() => { uploadRef.current = upload; }, [upload]);
  useEffect(() => () => revoke(uploadRef.current), []);

  const setUpload = useCallback((file: File) => {
    revoke(uploadRef.current);
    const next = { file, preview: URL.createObjectURL(file) };
    uploadRef.current = next;
    setUploadState(next);
    setChoice({ kind: 'upload' });
  }, []);

  const load = useCallback((p: MemorialPageDetail, isAdmin: boolean) => {
    const source = p.animation_source ?? null;
    setStored(source);
    const production = p.portrait_animation_status ?? 'none';
    setStatus(production);
    setVideoUrl(p.portrait_animated_url);
    setLocked(!isAdmin && !EDITABLE.includes(production));
    setConsent(false);
    if (source?.media_type === 'animation_source') {
      setUploadState({ id: source.id, preview: source.file_url });
      setChoice({ kind: 'upload' });
    } else {
      setUploadState(null);
      setChoice(source?.media_type === 'photo' ? { kind: 'gallery', key: source.id } : { kind: 'main' });
    }
  }, []);

  /** A gallery photo left the form: a choice pointing at it falls back to the main photo. */
  const forgetGallery = useCallback((key: string) => {
    setChoice((c) => (c.kind === 'gallery' && c.key === key ? { kind: 'main' } : c));
  }, []);

  return {
    choice, setChoice, upload, setUpload, consent, setConsent,
    stored, locked, status, videoUrl, load, forgetGallery,
  };
}

export type AnimationApi = ReturnType<typeof useAnimationChoice>;
