'use client';

import { FOCUS } from '@/components/ui/styles';

interface ConsentSwitchProps {
  checked: boolean;
  onChange?: (checked: boolean) => void;
  disabled?: boolean;
  /** Id of the element that names the switch (the category title). */
  labelledBy: string;
  describedBy?: string;
}

/** On/off switch (role="switch") with a 44px touch target. Off: outlined track (3:1 like fields); on: ink. */
export const ConsentSwitch = ({ checked, onChange, disabled = false, labelledBy, describedBy }: ConsentSwitchProps) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    aria-labelledby={labelledBy}
    aria-describedby={describedBy}
    disabled={disabled}
    onClick={() => onChange?.(!checked)}
    className={`group shrink-0 grid place-items-center w-14 h-11 rounded-full disabled:cursor-not-allowed ${FOCUS}`}
  >
    <span
      aria-hidden="true"
      className={`relative w-11 h-6 rounded-full transition-colors duration-300 ${
        checked ? 'bg-ink' : 'bg-white inset-ring-[1.5px] inset-ring-ink/50'
      } ${disabled ? 'opacity-60' : ''}`}
    >
      <span
        className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full transition-transform duration-300 motion-reduce:transition-none ${
          checked ? 'translate-x-5 bg-white shadow-chip' : 'translate-x-0 bg-ink/70'
        }`}
      />
    </span>
  </button>
);
