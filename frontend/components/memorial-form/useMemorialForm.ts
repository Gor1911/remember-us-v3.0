'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { pages, payments } from '@/app/lib/api';
import type { MemorialPageDetail, PackageType } from '@/app/lib/types';
import { checkoutErrorMessage } from '@/components/payments/useCheckout';
import { saveAnimationChoice } from './animationSave';
import {
  EMPTY_FORM, MAX_PHOTOS, MIN_BIOGRAPHY_LENGTH, formFromPage, getDateErrors, getLifeErrors,
  type FormState, type PhotoEntry,
} from './formTypes';
import { stepsFor, type StepId } from './formSteps';
import { createPayload, syncMedia, updatePayload } from './memorialSave';
import { choiceChanged, entryKey, resolveChoice, useAnimationChoice } from './useAnimationChoice';

export interface SavedResult {
  warning: string;
  /** The save also sent the memorial back to review (a draft returned by a reviewer). */
  resubmitted: boolean;
}

/**
 * A draft that has been paid for or published before was sent back by a reviewer: saving the
 * owner's fixes must put it back in the review queue, or it waits in draft for nobody.
 */
const needsResubmit = (p: MemorialPageDetail) =>
  p.state === 'draft' && (!!p.is_paid || !!p.has_published_version);

export interface CreatedResult {
  submitted: boolean;
  warning: string;
}

/** A plan chosen on the pricing page arrives as ?package=premium. */
const planFromUrl = (): PackageType =>
  typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('package') === 'premium'
    ? 'premium'
    : 'standard';

const revoke = (p: PhotoEntry | null | undefined) => {
  if (p?.file) URL.revokeObjectURL(p.preview);
};

/** Form state, photos, plan and Living portrait choice, and the create / save / pay flows. */
export function useMemorialForm(isAdmin: boolean, mode: 'create' | 'edit') {
  const [stepState, setStep]            = useState<StepId>('plan');
  const [plan, setPlan]                 = useState<PackageType>(planFromUrl);
  /** Edit flow: the memorial was bought with Premium. */
  const [editPremium, setEditPremium]   = useState(false);
  const [form, setForm]                 = useState<FormState>(EMPTY_FORM);
  const [photos, setPhotos]             = useState<PhotoEntry[]>([]);
  /** Main photo, uploaded separately from the gallery. */
  const [portrait, setPortraitState]    = useState<PhotoEntry | null>(null);
  /** Stored media the family removed while editing; deleted on save. */
  const [removedIds, setRemovedIds]     = useState<string[]>([]);
  const [submitting, setSubmitting]     = useState(false);
  const [uploadStatus, setUploadStatus] = useState('');
  const [apiError, setApiError]         = useState('');
  const [created, setCreated]           = useState<CreatedResult | null>(null);
  /** Edit flow: set after a successful save (warning text, possibly empty). */
  const [saved, setSaved]               = useState<SavedResult | null>(null);
  const resubmitOnSave = useRef(false);
  /** Slug of the draft once it exists; after that the family only pays (or pays later). */
  const [draftSlug, setDraftSlug]       = useState<string | null>(null);
  const [draftWarning, setDraftWarning] = useState('');
  const [paying, setPaying]             = useState(false);
  const [payError, setPayError]         = useState('');
  const anim = useAnimationChoice();

  const photosRef = useRef(photos);
  const portraitRef = useRef(portrait);
  useEffect(() => { photosRef.current = photos; }, [photos]);
  useEffect(() => { portraitRef.current = portrait; }, [portrait]);
  useEffect(() => () => {
    photosRef.current.forEach(revoke);
    revoke(portraitRef.current);
  }, []);

  const steps = stepsFor({ mode, isAdmin, plan, editPremium });
  // The list depends on the plan and the role, so a stored step may no longer exist.
  const step: StepId = steps.includes(stepState) ? stepState : steps[0];
  const stepIndex = steps.indexOf(step);
  const goNext = useCallback(() => setStep(steps[Math.min(stepIndex + 1, steps.length - 1)]), [steps, stepIndex]);
  const goBack = useCallback(() => setStep(steps[Math.max(stepIndex - 1, 0)]), [steps, stepIndex]);

  /** Edit flow: fill the form from the stored memorial. */
  const { load: loadAnimation } = anim;
  const load = useCallback((p: MemorialPageDetail) => {
    resubmitOnSave.current = needsResubmit(p);
    setForm(formFromPage(p));
    const main = p.media_files.find((m) => m.is_primary_portrait) ?? null;
    setPortraitState(main ? { id: main.id, preview: main.file_url } : null);
    setPhotos(
      p.media_files
        .filter((m) => m.media_type === 'photo')
        .sort((a, b) => a.order - b.order)
        .map((m) => ({ id: m.id, preview: m.file_url, caption: m.caption, savedCaption: m.caption })),
    );
    setRemovedIds([]);
    setEditPremium(p.package_type === 'premium');
    loadAnimation(p, isAdmin);
  }, [isAdmin, loadAnimation]);

  const markRemoved = useCallback((id: string | undefined) => {
    if (id) setRemovedIds((ids) => (ids.includes(id) ? ids : [...ids, id]));
  }, []);

  const setPortrait = useCallback((file: File | null) => {
    const prev = portraitRef.current;
    revoke(prev);
    // A replaced main photo is swapped server-side on upload; a removed one must be deleted.
    if (!file) markRemoved(prev?.id);
    const next = file ? { file, preview: URL.createObjectURL(file) } : null;
    portraitRef.current = next;
    setPortraitState(next);
  }, [markRemoved]);

  const set = useCallback(<K extends keyof FormState>(key: K, val: FormState[K]) => {
    setForm((f) => ({ ...f, [key]: val }));
  }, []);

  const addPhotos = useCallback((files: File[]) => {
    setPhotos((prev) => {
      const next = [...prev];
      for (const file of files) {
        if (next.length >= MAX_PHOTOS) break;
        next.push({ file, preview: URL.createObjectURL(file) });
      }
      return next;
    });
  }, []);

  const { forgetGallery } = anim;
  const removePhoto = useCallback((index: number) => {
    const gone = photosRef.current[index];
    if (!gone) return;
    forgetGallery(entryKey(gone));
    revoke(gone);
    markRemoved(gone.id);
    setPhotos((prev) => prev.filter((p) => p !== gone));
  }, [markRemoved, forgetGallery]);

  const setCaption = useCallback((index: number, caption: string) => {
    setPhotos((prev) => prev.map((p, i) => (i === index ? { ...p, caption } : p)));
  }, []);

  const portraitStepShown = steps.includes('portrait');
  const animationTarget = resolveChoice(anim.choice, portrait, photos, anim.upload);
  const animationChanged = mode === 'edit' && choiceChanged(anim.choice, animationTarget, anim.stored);
  /** Consent is asked for a new memorial, and again when an edit picks a different photo. */
  const needsConsent = mode === 'create' || animationChanged;

  const dateErrors = getDateErrors(form);
  const lifeErrors = getLifeErrors(form);
  const bioOk = form.biography.trim().length >= MIN_BIOGRAPHY_LENGTH;
  const nameOk = !!form.first_name.trim() && !!form.last_name.trim();
  const canNext =
    step === 'about' ? nameOk && Object.keys(dateErrors).length === 0
    : step === 'story' ? bioOk
    : step === 'life' ? Object.keys(lifeErrors).length === 0
    : step === 'portrait' ? anim.locked || (!!animationTarget && (!needsConsent || anim.consent))
    : true;

  /** Sends the portrait choice when this flow shows the step and the photo may still change. */
  const saveAnimation = (slug: string, uploadedIds: Map<string, string>) =>
    portraitStepShown && !anim.locked && (mode === 'create' || animationChanged)
      ? saveAnimationChoice({ slug, choice: anim.choice, target: animationTarget, stored: anim.stored, uploadedIds })
      : Promise.resolve(null);

  const checkout = useCallback(async (slug: string) => {
    setPaying(true);
    setPayError('');
    const res = await payments.checkout(slug, plan, plan === 'premium' && anim.consent);
    if (res.success) {
      window.location.assign(res.data.checkout_url);
      return; // stay busy while the browser navigates
    }
    setPayError(checkoutErrorMessage(res.code, res.error));
    setPaying(false);
  }, [plan, anim.consent]);

  /**
   * Create flow: draft → photos → portrait choice, then (owner) payment or (admin) review.
   * `pay: false` saves the draft to pay later. Resolves to the draft slug and any warning.
   */
  const create = async (pay: boolean): Promise<{ slug: string; warning: string } | null> => {
    if (submitting || paying) return null;
    if (draftSlug) {
      if (pay) await checkout(draftSlug);
      return { slug: draftSlug, warning: draftWarning };
    }
    setSubmitting(true);
    setApiError('');
    setUploadStatus('Saving…');

    const res = await pages.create(createPayload(form));
    if (!res.success) {
      setApiError(res.error);
      setUploadStatus('');
      setSubmitting(false);
      return null;
    }
    const slug = res.data.slug;
    const { problems, uploadedIds } = await syncMedia({ slug, portrait, photos, removedIds: [], onStatus: setUploadStatus });
    const animationProblem = await saveAnimation(slug, uploadedIds);
    if (animationProblem) problems.push(animationProblem);
    const warning = problems.join(' ');

    if (!isAdmin) {
      // Drafts are free; paying submits for review. With a warning, stay so it can be read first.
      setUploadStatus('');
      setSubmitting(false);
      setDraftSlug(slug);
      setDraftWarning(warning);
      if (pay && !warning) await checkout(slug);
      return { slug, warning };
    }

    setUploadStatus('Sending for review…');
    const sub = await pages.submit(slug);
    const warnings = [warning];
    if (!sub.success) warnings.push(sub.error);
    setUploadStatus('');
    setSubmitting(false);
    setCreated({ submitted: sub.success, warning: warnings.filter(Boolean).join(' ') });
    return { slug, warning };
  };

  /** Edit flow: text and life rows in one PATCH, then photo changes, then the portrait choice. */
  const save = async (slug: string) => {
    if (submitting) return;
    setSubmitting(true);
    setApiError('');
    setUploadStatus('Saving changes…');

    const res = await pages.update(slug, updatePayload(form));
    if (!res.success) {
      setApiError(res.error);
      setUploadStatus('');
      setSubmitting(false);
      return;
    }
    const { problems, uploadedIds } = await syncMedia({ slug, portrait, photos, removedIds, onStatus: setUploadStatus });
    const animationProblem = await saveAnimation(slug, uploadedIds);
    if (animationProblem) problems.push(animationProblem);

    let resubmitted = false;
    if (resubmitOnSave.current && !isAdmin) {
      setUploadStatus('Sending for review…');
      const sub = await pages.submit(slug);
      resubmitted = sub.success;
      if (sub.success) resubmitOnSave.current = false;
      else problems.push(`We saved your changes but couldn’t send them for review (${sub.error}). Use “Resubmit for review” on your memorials page.`);
    }
    setUploadStatus('');
    setSubmitting(false);
    setSaved({ warning: problems.join(' '), resubmitted });
  };

  return {
    step, steps, setStep, goNext, goBack, plan, setPlan,
    form, setForm, set, photos, addPhotos, removePhoto, setCaption, portrait, setPortrait,
    anim, animationTarget, needsConsent, portraitStepShown,
    dateErrors, lifeErrors, canNext, submitting, uploadStatus, apiError,
    created, create, saved, save, load, draftSlug, draftWarning, paying, payError,
  };
}

export type FormApi = ReturnType<typeof useMemorialForm>;
