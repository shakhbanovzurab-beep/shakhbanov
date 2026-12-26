"use client";

import { useCallback, useSyncExternalStore } from "react";

import { applyTheme, readPreference, readTheme, subscribeTheme } from "@/shared/lib/theme";

import { playSwitchClick } from "../lib/switch-sound";

/**
 * Ретро-выключатель темы из прототипа: вертикальная колба с бегунком, который
 * переезжает сверху вниз. Анимация — только top, .34s.
 *
 * Кнопка переключает светлую и тёмную, а третье состояние — «как в системе» —
 * живёт в настройках кабинета: держать три состояния на одном двухпозиционном
 * выключателе значит сделать непонятным оба нажатия. Пока выбрано «как в
 * системе», кнопка показывает то, что показывает система, и первое нажатие
 * фиксирует противоположное.
 *
 * Стоит в одной капсуле с тумблером языка, поэтому фона у кнопки нет — только
 * ховер: капсулу рисует шапка.
 */
export function ThemeToggle({ label }: { label: string }) {
  // На сервере темы нет: отдаём светлую, чтобы разметка совпала с первым кадром.
  const theme = useSyncExternalStore(subscribeTheme, readTheme, () => "light" as const);

  const toggle = useCallback(() => {
    playSwitchClick();
    applyTheme(readTheme() === "dark" ? "light" : "dark");
  }, []);

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      aria-pressed={theme === "dark"}
      title={label}
      className="grid size-7 flex-none place-items-center rounded-full transition-colors hover:bg-[color-mix(in_srgb,var(--color-text)_8%,transparent)]"
    >
      <span
        aria-hidden
        className="relative block h-[19px] w-[11px] rounded-full border border-[color-mix(in_srgb,var(--color-text)_38%,transparent)]"
      >
        <span
          className="absolute right-px left-px h-[44%] rounded-full bg-[var(--color-text)] opacity-90 transition-[top] duration-[340ms] ease-[cubic-bezier(.34,1.5,.5,1)]"
          style={{ top: theme === "dark" ? "54%" : "2px" }}
        />
      </span>
    </button>
  );
}

/** Что выбрано сейчас — нужно вкладке настроек, чтобы показать активный пункт. */
export function useThemePreference() {
  return useSyncExternalStore(subscribeTheme, readPreference, () => "system" as const);
}
