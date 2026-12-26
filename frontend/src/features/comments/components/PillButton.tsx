"use client";

import type { ReactNode } from "react";

/** Круглая кнопка пилюли 28×28. */
export function PillButton({
  label,
  onPress,
  children,
}: {
  label: string;
  onPress: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onPress}
      aria-label={label}
      title={label}
      className="grid size-7 place-items-center rounded-full transition-colors duration-[160ms] hover:bg-[color-mix(in_srgb,var(--color-bg)_18%,transparent)]"
    >
      {children}
    </button>
  );
}
