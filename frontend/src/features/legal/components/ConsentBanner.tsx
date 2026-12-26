"use client";

import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { useConsent } from "./ConsentProvider";
import { LegalLink } from "./LegalLink";

const BUTTON =
  "rounded-full border border-[var(--color-text)] px-5 py-2 text-[14px] font-bold whitespace-nowrap transition-opacity hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)]";

/**
 * Вопрос о необязательных cookie.
 *
 * «Принять» и «Отклонить» одного веса и стоят рядом: согласие, которое
 * проще дать, чем не дать, — не свободное, а свободным его требует часть 1
 * статьи 9 152-ФЗ. Закрытие плашки без ответа согласием не считается — его и
 * нет: крестика у плашки нет, и до ответа ни один счётчик не загружен.
 */
export function ConsentBanner({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const { state, actions } = useConsent();
  if (!state.pending || state.settingsOpen) return null;

  return (
    // Полоса во всю ширину только центрирует карточку и событий не ловит —
    // как у уведомления о cookie, на месте которого она стоит.
    <div
      role="region"
      aria-label={t.consentLabel}
      className="cookie-notice pointer-events-none fixed inset-x-0 bottom-6 z-[93] flex justify-center px-5 max-md:bottom-3 max-md:px-2.5"
    >
      <div className="fu pointer-events-auto flex max-w-[720px] flex-col gap-4 rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-6 py-5 shadow-[var(--shadow-md)]">
        <div>
          <p className="m-0 mb-1 font-[family-name:var(--font-heading)] text-[15px] leading-[1.3] font-bold tracking-[-0.01em]">
            {t.consentTitle}
          </p>
          {/* Получатели (Метрика, Google) в плашке не перечисляются — решение
              владельца от 09.10.2026: они названы в окне «Настроить» и в
              политике cookie по ссылке «Подробнее». Правовая оценка —
              docs/legal/README.md, раздел 8, ЮП-4. */}
          <p className="m-0 text-[14px] leading-[1.5] opacity-74">{t.consentText}</p>
          {/* Отступ между фразами — только на широком экране: на телефоне
              вторая фраза идёт сразу следующей строкой. */}
          <p className="m-0 text-[14px] leading-[1.5] opacity-74 md:mt-1">
            {t.consentChange}{" "}
            <LegalLink
              slug="cookies"
              locale={locale}
              className="underline underline-offset-2 hover:text-[var(--color-accent-700)]"
            >
              {t.consentMore}
            </LegalLink>
          </p>
        </div>
        {/* На телефоне — сетка «два и один»: «Принять» и «Отклонить» делят
            строку поровну, «Настроить» под ними во всю ширину. Шире — одна
            строка, как была. */}
        <div className="grid grid-cols-2 gap-2.5 md:flex md:flex-wrap">
          <button
            type="button"
            onClick={() => actions.choose(state.active)}
            className={`${BUTTON} bg-[var(--color-text)] text-[var(--color-bg)]`}
          >
            {t.consentAccept}
          </button>
          <button
            type="button"
            onClick={() => actions.choose([])}
            className={`${BUTTON} bg-[var(--color-text)] text-[var(--color-bg)]`}
          >
            {t.consentReject}
          </button>
          <button type="button" onClick={actions.openSettings} className={`${BUTTON} col-span-2`}>
            {t.consentCustomize}
          </button>
        </div>
      </div>
    </div>
  );
}
