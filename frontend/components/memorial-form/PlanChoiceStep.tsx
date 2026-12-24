import type { PackageType, Plan } from '@/app/lib/types';
import { PlanCards } from '@/components/payments/PlanCards';
import { LIFETIME_FOOTNOTE, PRICE_NOTE } from '@/components/pricing/plans';
import { HINT } from '@/components/ui/styles';

interface PlanChoiceStepProps {
  selected: PackageType;
  onSelect: (plan: PackageType) => void;
  /** Prices from the API; null while loading or when the call failed (copy prices are shown). */
  plans: Plan[] | null;
}

/** First create-flow step: choose the plan. Nothing is paid until after the preview. */
export const PlanChoiceStep = ({ selected, onSelect, plans }: PlanChoiceStepProps) => (
  <div className="flex flex-col gap-6">
    <div className="flex flex-col gap-2">
      <h2 className="type-card-heading text-ink">Choose a plan</h2>
      <p className="type-body text-muted">
        You pay once, after you have seen the finished memorial. You can change the plan at any step.
      </p>
    </div>
    <PlanCards idPrefix="create-plan" selected={selected} onSelect={onSelect} plans={plans} />
    <div className="flex flex-col gap-1">
      <p className="type-caption font-medium text-ink">{PRICE_NOTE}</p>
      <p className={HINT}>{LIFETIME_FOOTNOTE}</p>
    </div>
  </div>
);
