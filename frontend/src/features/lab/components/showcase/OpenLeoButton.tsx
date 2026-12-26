"use client";

import { useLeo } from "@/features/leo/components/LeoProvider";

/** Открывает панель Лео: у агента нет блока на странице, его лицо — сама панель. */
export function OpenLeoButton() {
  const { actions } = useLeo();
  return (
    <button
      type="button"
      onClick={actions.open}
      className="rounded-full bg-[var(--color-accent)] px-6 py-3 text-[15px] font-semibold text-[var(--color-on-accent)]"
    >
      Открыть Лео
    </button>
  );
}
