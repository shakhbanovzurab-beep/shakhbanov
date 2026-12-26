"use client";

import { useEffect, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { isGranted } from "../lib/consent-store";
import type { ConsentCategory, TrackerConfig } from "../lib/trackers";
import { useConsent } from "./ConsentProvider";

const TITLE_ID = "consent-settings-title";

/**
 * Подпись и пояснение категории — из словаря, чтобы текст был на языке
 * страницы. Метрика и Google упоминаются, только когда подключены: читатель
 * соглашается на то, что есть, а не на то, что может появиться.
 */
function describe(t: ReturnType<typeof getDictionary>, category: ConsentCategory, config: TrackerConfig) {
  if (category === "advertising") return { name: t.consentAdvertising, text: t.consentAdvertisingText };
  const services = [
    config.metrika === undefined ? null : t.consentMetrikaText,
    config.gtm === undefined ? null : t.consentGoogleText,
  ].filter((text) => text !== null);
  return { name: t.consentAnalytics, text: [t.consentAnalyticsText, ...services].join(" ") };
}

/**
 * Выбор по категориям. Открывается из плашки и из подвала — второе и есть
 * способ отозвать согласие так же просто, как оно дано.
 *
 * Переключатели стоят в положении текущего выбора. Пока читатель не
 * отвечал, «Статистика и рекомендации» отмечена — решение владельца от
 * 09.10.2026; согласием становится только нажатие «Сохранить выбор», а
 * правовая оценка отметки по умолчанию — docs/legal/README.md, раздел 8.
 */
export function ConsentSettings({ locale }: { locale: Locale }) {
  const { state } = useConsent();
  if (!state.settingsOpen) return null;
  return <SettingsDialog locale={locale} />;
}

function SettingsDialog({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const { state, actions } = useConsent();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [granted, setGranted] = useState<ConsentCategory[]>(() => {
    const asked = new Set(state.record?.asked);
    return state.active.filter((category) =>
      asked.has(category) ? isGranted(state.record, category) : category === "analytics",
    );
  });

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog.showModal();
    return () => {
      dialog.close();
      opener?.focus();
    };
  }, []);

  const checked = new Set(granted);
  const toggle = (category: ConsentCategory, on: boolean) =>
    setGranted((current) => (on ? [...current, category] : current.filter((c) => c !== category)));

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={TITLE_ID}
      onCancel={(event) => {
        event.preventDefault();
        actions.closeSettings();
      }}
      className="m-auto w-[min(480px,calc(100vw-32px))] rounded-[24px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-6 text-[var(--color-text)] shadow-[var(--shadow-lg)] backdrop:bg-black/40"
    >
      <h2 id={TITLE_ID} className="m-0 mb-4 text-[22px] leading-[1.2] tracking-[-0.02em]">
        {t.consentSettings}
      </h2>
      <ul className="m-0 flex list-none flex-col gap-4 p-0">
        <li>
          <label className="flex items-start gap-3 opacity-70">
            <input type="checkbox" checked disabled className="mt-1 size-4" />
            <span>
              <span className="block text-[15px] font-bold">{t.consentNecessary}</span>
              <span className="block text-[13px] leading-[1.5]">{t.consentNecessaryText}</span>
            </span>
          </label>
        </li>
        {state.active.map((category) => {
          const { name, text } = describe(t, category, state.config);
          return (
            <li key={category}>
              <label className="flex cursor-pointer items-start gap-3">
                <input
                  type="checkbox"
                  name={category}
                  checked={checked.has(category)}
                  onChange={(event) => toggle(category, event.target.checked)}
                  className="mt-1 size-4 accent-[var(--color-accent)]"
                />
                <span>
                  <span className="block text-[15px] font-bold">{name}</span>
                  <span className="block text-[13px] leading-[1.5] opacity-74">{text}</span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      <div className="mt-6 flex flex-wrap gap-2.5">
        <button
          type="button"
          onClick={() => actions.choose(granted)}
          className="rounded-full bg-[var(--color-text)] px-5 py-2 text-[14px] font-bold text-[var(--color-bg)] hover:opacity-90"
        >
          {t.consentSave}
        </button>
        <button
          type="button"
          onClick={actions.closeSettings}
          className="rounded-full border border-[var(--color-divider)] px-5 py-2 text-[14px] font-bold hover:opacity-90"
        >
          {t.close}
        </button>
      </div>
    </dialog>
  );
}
