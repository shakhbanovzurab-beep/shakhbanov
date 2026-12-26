"use client";

import { useConsent } from "./ConsentProvider";

/**
 * «Настройки cookie» в подвале: отзыв согласия должен быть не сложнее, чем
 * его дача (ч. 2 ст. 9 152-ФЗ — отозвать можно в любой момент).
 */
export function ConsentSettingsButton({ label, className }: { label: string; className?: string }) {
  const { actions } = useConsent();
  return (
    <button type="button" onClick={actions.openSettings} className={className}>
      {label}
    </button>
  );
}
