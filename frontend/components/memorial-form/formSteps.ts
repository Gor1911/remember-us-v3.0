import type { PackageType } from '@/app/lib/types';

/** Steps by name, so the list can change with the plan without renumbering anything. */
export type StepId = 'plan' | 'about' | 'story' | 'life' | 'photos' | 'portrait' | 'preview';

export const STEP_LABELS: Record<StepId, string> = {
  plan: 'Plan',
  about: 'About them',
  story: 'Story',
  life: 'Life',
  photos: 'Photos',
  portrait: 'Living portrait',
  preview: 'Preview',
};

interface StepOptions {
  mode: 'create' | 'edit';
  isAdmin: boolean;
  plan: PackageType;
  /** Edit flow: the memorial has a Premium plan, so its portrait photo can be reviewed. */
  editPremium: boolean;
}

/**
 * The steps of one flow. A family creating a memorial picks the plan first and pays after the
 * preview; the Living portrait step exists only with Premium. Admins create without paying.
 */
export function stepsFor({ mode, isAdmin, plan, editPremium }: StepOptions): StepId[] {
  const paying = mode === 'create' && !isAdmin;
  const portrait = paying ? plan === 'premium' : mode === 'edit' && editPremium;
  return [
    ...(paying ? (['plan'] as const) : []),
    'about', 'story', 'life', 'photos',
    ...(portrait ? (['portrait'] as const) : []),
    'preview',
  ];
}
