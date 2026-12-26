'use client';

import { useEffect, useMemo, useRef, type ReactNode } from 'react';
import { canOptimizeImage } from '@/app/lib/config';
import type { LivingView } from '@/components/memorial/profile/types';
import { usePlans } from '@/components/payments/useCheckout';
import { CARD, NOTICE_ERROR, NOTICE_WARN } from '@/components/ui/styles';
import { BasicInfoStep } from './BasicInfoStep';
import { FormNavigation } from './FormNavigation';
import { formToView } from './formToView';
import { STEP_LABELS } from './formSteps';
import { LifeStep } from './LifeStep';
import { LivingPortraitStep } from './LivingPortraitStep';
import { PhotoStep } from './PhotoStep';
import { PlanChoiceStep } from './PlanChoiceStep';
import { PlanSummary, PlanUpsell } from './PlanExtras';
import { PreviewStep } from './PreviewStep';
import { StepProgress } from './StepProgress';
import { StoryStep } from './StoryStep';
import type { FormApi } from './useMemorialForm';

interface MemorialFormFlowProps {
  f: FormApi;
  mode: 'create' | 'edit';
  isAdmin: boolean;
  /** Edit flow: the memorial being edited. */
  slug?: string;
  /** Shown above the preview (what saving will do). */
  previewNotice?: ReactNode;
}

/**
 * The living portrait block on the preview: the finished video when an edited memorial has one,
 * otherwise the chosen photo with a note on when it comes to life.
 */
function previewLiving(f: FormApi, mode: 'create' | 'edit'): LivingView | null {
  if (!f.portraitStepShown || !f.animationTarget) return null;
  const poster = f.animationTarget.preview;
  if (mode === 'edit' && f.anim.status === 'done' && f.anim.videoUrl) {
    return { src: f.anim.videoUrl, poster, unoptimized: !canOptimizeImage(poster) };
  }
  return {
    pending: true,
    poster,
    unoptimized: !canOptimizeImage(poster),
    note: mode === 'create' ? 'Comes to life within 24 hours of approval' : 'Being prepared by our team',
  };
}

export const MemorialFormFlow = ({ f, mode, isAdmin, slug, previewNotice }: MemorialFormFlowProps) => {
  const { step, form, photos, portrait, anim } = f;
  const editing = mode === 'edit';
  const paying = !editing && !isAdmin;
  const { plans } = usePlans();
  const stepRef = useRef<HTMLDivElement>(null);
  const firstRender = useRef(true);

  // Move focus to the new step so keyboard and screen-reader users start at its top.
  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; }
    stepRef.current?.focus({ preventScroll: true });
    stepRef.current?.scrollIntoView({ block: 'start', behavior: 'auto' });
  }, [step]);

  const living = step === 'preview' ? previewLiving(f, mode) : null;
  const view = useMemo(
    () => (step === 'preview' ? formToView(form, portrait, photos, living) : null),
    // `living` is rebuilt every render; its inputs are the dependencies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [step, form, portrait, photos, living?.poster, living?.pending],
  );

  return (
    <>
      <StepProgress step={f.steps.indexOf(step)} steps={f.steps.map((s) => STEP_LABELS[s])} />
      {paying && step !== 'plan' && !f.draftSlug && (
        <PlanSummary plan={f.plan} plans={plans} onChange={() => f.setStep('plan')} />
      )}

      <div ref={stepRef} tabIndex={-1} className="outline-none scroll-mt-24">
        {step === 'plan' && <PlanChoiceStep selected={f.plan} onSelect={f.setPlan} plans={plans} />}
        {step === 'about' && (
          <BasicInfoStep
            form={form} onChange={f.set} dateErrors={f.dateErrors} typeLocked={editing}
            portrait={portrait} onPortraitSelect={f.setPortrait} onPortraitRemove={() => f.setPortrait(null)}
          />
        )}
        {step === 'story' && <StoryStep value={form.biography} onChange={(v) => f.set('biography', v)} editing={editing} />}
        {step === 'life' && <LifeStep form={form} onChange={f.set} errors={f.lifeErrors} />}
        {step === 'photos' && (
          <div className={`${CARD} md:p-8 flex flex-col gap-5`}>
            <div className="flex flex-col gap-2">
              <h2 className="type-card-heading text-ink">Family photos</h2>
              <p className="type-body text-muted">
                Up to 10 photos for the gallery. Optional — the main photo is set on the first step.
              </p>
            </div>
            <PhotoStep photos={photos} onAdd={f.addPhotos} onRemove={f.removePhoto} onCaption={f.setCaption} />
          </div>
        )}
        {step === 'portrait' && (
          <LivingPortraitStep
            portrait={portrait} photos={photos} upload={anim.upload}
            choice={anim.choice} onChoose={anim.setChoice} onUpload={anim.setUpload} target={f.animationTarget}
            consent={anim.consent} onConsent={anim.setConsent} showConsent={f.needsConsent} locked={anim.locked}
          />
        )}
        {step === 'preview' && view && (
          <div className="flex flex-col gap-5">
            <PreviewStep view={view} apiError={f.apiError} uploadStatus={f.uploadStatus} notice={previewNotice} />
            {paying && f.plan === 'standard' && !f.draftSlug && (
              <PlanUpsell plans={plans} onAdd={() => { f.setPlan('premium'); f.setStep('portrait'); }} />
            )}
            {f.draftWarning && <p role="alert" className={NOTICE_WARN}>{f.draftWarning}</p>}
            {f.payError && <p role="alert" className={NOTICE_ERROR}>{f.payError}</p>}
          </div>
        )}
      </div>

      <FormNavigation f={f} mode={mode} isAdmin={isAdmin} slug={slug} plans={plans} />
    </>
  );
};
