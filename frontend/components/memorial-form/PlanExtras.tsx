import type { PackageType, Plan } from '@/app/lib/types';
import { planPrice, upgradePrice } from '@/components/payments/PlanCards';
import { PLANS } from '@/components/pricing/plans';
import { SparkIcon } from '@/components/ui/icons';
import { BTN_SECONDARY, LINK } from '@/components/ui/styles';

interface PlanSummaryProps {
  plan: PackageType;
  plans: Plan[] | null;
  onChange: () => void;
}

/** "Plan: Premium · $149  Change" under the progress row, so the choice stays visible and reversible. */
export const PlanSummary = ({ plan, plans, onChange }: PlanSummaryProps) => (
  <p className="-mt-6 mb-8 type-caption text-muted">
    Plan:{' '}
    <span className="text-ink font-medium">
      {PLANS.find((p) => p.id === plan)?.name} · {planPrice(plan, plans)}
    </span>{' '}
    <button type="button" onClick={onChange} className={`ml-2 type-caption font-medium ${LINK}`}>
      Change
    </button>
  </p>
);

interface PlanUpsellProps {
  plans: Plan[] | null;
  onAdd: () => void;
}

/** On the preview of a Standard memorial: the one thing Premium adds, offered once and calmly. */
export const PlanUpsell = ({ plans, onAdd }: PlanUpsellProps) => {
  const extra = upgradePrice(plans);
  return (
    <div className="rounded-tile bg-sand p-5 md:p-6 flex flex-col sm:flex-row gap-4 sm:items-center sm:justify-between">
      <div className="flex gap-3">
        <SparkIcon className="w-6 h-6 text-bronze shrink-0" />
        <div className="flex flex-col gap-1">
          <p className="type-action font-medium text-ink">Add a living portrait</p>
          <p className="type-caption text-muted">
            Our team brings a photo you choose to life with gentle AI animation. Premium costs {extra} more.
          </p>
        </div>
      </div>
      <button type="button" onClick={onAdd} className={`${BTN_SECONDARY} shrink-0`}>
        Add for {extra}
      </button>
    </div>
  );
};
