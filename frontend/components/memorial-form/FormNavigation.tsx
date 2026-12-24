'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import type { Plan } from '@/app/lib/types';
import { planPrice } from '@/components/payments/PlanCards';
import { ArrowIcon } from '@/components/ui/icons';
import { BTN_PRIMARY, BTN_SECONDARY, LINK } from '@/components/ui/styles';
import type { FormApi } from './useMemorialForm';

interface FormNavigationProps {
  f: FormApi;
  mode: 'create' | 'edit';
  isAdmin: boolean;
  /** Edit flow: the memorial being edited. */
  slug?: string;
  plans: Plan[] | null;
}

const Spinner = () => (
  <span aria-hidden="true" className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin motion-reduce:animate-none" />
);

/** Why "Continue" is disabled, in plain words. */
function blockedReason(f: FormApi): string {
  if (f.canNext) return '';
  switch (f.step) {
    case 'about':
      return f.form.first_name.trim() && f.form.last_name.trim()
        ? 'Fix the highlighted dates to continue.'
        : 'Add a first and last name to continue.';
    case 'story': return 'Write a few sentences of their story to continue.';
    case 'life': return 'Fix the highlighted rows to continue.';
    case 'portrait': return f.animationTarget ? 'Tick the consent box to continue.' : 'Choose a photo to continue.';
    default: return '';
  }
}

/**
 * Back / Continue, and on the preview the final action: save changes (edit), send for review (admin),
 * or save and pay (family). Once the draft exists the family can only pay now or later.
 */
export const FormNavigation = ({ f, mode, isAdmin, slug, plans }: FormNavigationProps) => {
  const router = useRouter();
  const editing = mode === 'edit';
  const paying = !editing && !isAdmin;
  const index = f.steps.indexOf(f.step);
  const nextStep = f.steps[index + 1];
  const busy = f.submitting || f.paying;
  const reason = blockedReason(f);

  const nextLabel =
    f.step === 'life' && !f.form.timeline.length && !f.form.awards.length ? 'Skip for now'
    : nextStep === 'preview' ? 'See the preview'
    : 'Continue';
  const finalLabel = editing ? 'Save changes'
    : isAdmin ? 'Send for review'
    : f.draftSlug ? 'Continue to secure payment'
    : `Save and pay ${planPrice(f.plan, plans)}`;
  const busyLabel = f.paying ? 'Redirecting to payment…' : f.uploadStatus || 'Saving…';

  const finish = () => {
    if (editing && slug) void f.save(slug);
    else void f.create(true);
  };
  const payLater = async () => {
    const result = await f.create(false);
    if (result && !result.warning) router.push('/dashboard');
  };

  return (
    <div className="mt-8 flex flex-col gap-3">
      <div className="flex flex-wrap justify-between gap-3">
        <button
          type="button"
          onClick={f.goBack}
          disabled={index === 0 || busy || !!f.draftSlug}
          className={`${BTN_SECONDARY} ${index === 0 || f.draftSlug ? 'invisible' : ''}`}
        >
          <ArrowIcon direction="left" className="w-4 h-4" /> Back
        </button>

        {f.step !== 'preview' ? (
          <button
            type="button"
            onClick={f.goNext}
            disabled={!f.canNext}
            aria-describedby={reason ? 'step-blocked' : undefined}
            className={`${BTN_PRIMARY} ml-auto`}
          >
            {nextLabel} <ArrowIcon className="w-4 h-4" />
          </button>
        ) : (
          <div className="ml-auto flex flex-col-reverse sm:flex-row gap-3">
            {paying && (f.draftSlug
              ? <Link href="/dashboard" className={BTN_SECONDARY}>Pay later</Link>
              : <button type="button" onClick={() => void payLater()} disabled={busy} className={BTN_SECONDARY}>Save draft and pay later</button>
            )}
            <button type="button" onClick={finish} disabled={busy} aria-busy={busy} className={BTN_PRIMARY}>
              {busy ? <><Spinner /> {busyLabel}</> : <>{finalLabel} <ArrowIcon className="w-4 h-4" /></>}
            </button>
          </div>
        )}
      </div>
      {f.step !== 'preview' && reason && (
        <p id="step-blocked" className="type-caption text-muted text-right">{reason}</p>
      )}
      {paying && f.draftSlug && (
        <p className="type-caption text-muted text-right">
          Your draft is saved.{' '}
          <Link href={`/memorial/${f.draftSlug}/edit`} className={LINK}>Change the details</Link>
        </p>
      )}
    </div>
  );
};
