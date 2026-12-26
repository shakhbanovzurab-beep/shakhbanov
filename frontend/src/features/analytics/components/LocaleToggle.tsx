"use client";

import { usePathname } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";

import { pushGtmEvent } from "@/features/legal/lib/gtm";
import type { Locale } from "@/shared/api/types";

import { isSameTabClick, rememberLocaleSwitch, takeLocaleSwitch } from "../lib/locale-switch";
import { guessLocaleTarget, readLocaleTarget, subscribeHead } from "../lib/locale-target";

const LOCALES = ["ru", "en"] as const;

type LocaleToggleProps = {
  locale: Locale;
  /** Подсказка у недоступного языка: у этой страницы нет версии на нём. */
  unavailableLabel: string;
};

/**
 * Тумблер RU/EN. Живёт внутри общей капсулы настроек в шапке, поэтому своего
 * фона не имеет: рисует только бегунок и две подписи.
 *
 * Это ссылки, а не кнопки: у версий разные адреса, и читатель должен иметь
 * возможность открыть нужную в новой вкладке или поделиться ею.
 *
 * Обычный <a>, а не next/link, намеренно. Английская версия живёт под /en и
 * приводится к тем же страницам перезаписью в middleware, поэтому для
 * клиентского роутера оба адреса — один и тот же сегмент: он отдавал из кэша
 * уже загруженную русскую версию, и переключатель залипал. Полная навигация
 * заодно обновляет lang у <html>, шапку и метаданные: это единственный
 * переход между языками на сайте.
 *
 * Адрес другой версии берётся из hreflang самой страницы (см.
 * `readLocaleTarget`): у статьи он ведёт прямо на слаг перевода, без
 * промежуточного редиректа, а у статьи без перевода ссылки нет вовсе —
 * вместо 404 читатель видит неактивную подпись с объяснением.
 *
 * Событие `language_switch` для GTM ставится здесь же двумя половинами:
 * клик оставляет отметку, страница назначения её подтверждает
 * (`lib/locale-switch.ts`). Шапка живёт в макете и при переходах внутри
 * сайта не перемонтируется, поэтому подтверждение срабатывает ровно раз на
 * полную загрузку — ту, которой и происходит смена языка.
 */
export function LocaleToggle({ locale, unavailableLabel }: LocaleToggleProps) {
  const pathname = usePathname();
  const other: Locale = locale === "ru" ? "en" : "ru";
  const target = useSyncExternalStore(
    subscribeHead,
    () => readLocaleTarget(document, pathname, other),
    () => guessLocaleTarget(pathname, other),
  );

  useEffect(() => {
    const switched = takeLocaleSwitch(locale);
    if (switched === null) return;
    pushGtmEvent({ event: "language_switch", from_language: switched.from, to_language: switched.to });
  }, [locale]);

  return (
    <div className="relative flex h-7 items-center select-none">
      <span
        aria-hidden
        className="absolute top-0 h-7 w-8 rounded-full bg-[var(--color-bg)] shadow-[var(--shadow-sm)] transition-[left] duration-300 ease-[cubic-bezier(.34,1.4,.5,1)]"
        style={{ left: locale === "ru" ? "0" : "2rem" }}
      />
      {LOCALES.map((code) => {
        const className = "relative grid h-7 w-8 place-items-center text-[12px] font-bold tracking-[0.04em] transition-opacity";
        if (code === locale) {
          return (
            <span key={code} aria-current="true" className={className}>
              {code.toUpperCase()}
            </span>
          );
        }
        return target === null ? (
          <span
            key={code}
            aria-disabled="true"
            title={unavailableLabel}
            className={`${className} cursor-not-allowed opacity-30`}
          >
            {code.toUpperCase()}
            <span className="sr-only"> — {unavailableLabel}</span>
          </span>
        ) : (
          <a
            key={code}
            href={target}
            hrefLang={code}
            onClick={(event) => {
              if (isSameTabClick(event)) rememberLocaleSwitch(locale, code);
            }}
            className={`${className} opacity-58 hover:opacity-100`}
          >
            {code.toUpperCase()}
          </a>
        );
      })}
    </div>
  );
}
