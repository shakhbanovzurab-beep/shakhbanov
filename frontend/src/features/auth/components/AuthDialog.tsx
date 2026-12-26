"use client";

import { useEffect, useRef, type ReactNode } from "react";

import { AuthVideo } from "@/features/auth/components/AuthVideo";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Заголовок открытого шага: им окно подписано для чтения с экрана. */
export const AUTH_TITLE_ID = "auth-title";

type AuthDialogProps = {
  locale: Locale;
  onClose: () => void;
  children: ReactNode;
};

/**
 * Окно входа: видео слева, форма справа; на узком экране — только форма.
 *
 * Нативный `dialog` в модальном режиме сам держит фокус внутри, делает
 * остальную страницу инертной и рисует подложку. Сервер отдаёт окно
 * открытым, но не модальным — так оно видно и без скрипта, — а после
 * загрузки окно переоткрывается модально. Закрытие (Esc, крестик, клик по
 * подложке) решает не окно, а тот, кто его открыл: шаг назад по истории или
 * переход по адресу.
 *
 * Прокрутку страницы под окном гасит стиль `:has(.auth-dialog:modal)`, а
 * фокус после закрытия возвращается туда, где был до открытия.
 */
export function AuthDialog({ locale, onClose, children }: AuthDialogProps) {
  const t = getDictionary(locale);
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (dialog.open) dialog.close();
    dialog.showModal();
    // Первое поле шага, а не крестик: окно открывают, чтобы ввести адрес.
    dialog.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    return () => {
      dialog.close();
      opener?.focus();
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      open
      aria-labelledby={AUTH_TITLE_ID}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="auth-dialog"
    >
      {/* Подложка: клик мимо окна закрывает его. Отдельная кнопка, а не
          обработчик на самом dialog, — тот был бы кликом по неинтерактивному
          элементу. С клавиатуры к ней не попасть: для этого есть крестик. */}
      <button
        type="button"
        tabIndex={-1}
        aria-label={t.close}
        onClick={onClose}
        className="absolute inset-0 size-full cursor-default"
      />

      <div className="auth-panel relative grid w-[min(420px,calc(100vw-32px))] overflow-hidden rounded-[28px] bg-[var(--color-bg)] text-[var(--color-text)] shadow-[var(--shadow-lg)] min-[860px]:h-[min(640px,calc(100dvh-48px))] min-[860px]:w-[min(940px,calc(100vw-48px))] min-[860px]:grid-cols-2">
        {/* Фон — цвет «бумаги» по краю кадра, снятый с декодированного видео,
            а не с постера: видео браузер рисует чуть теплее картинки. */}
        <div className="relative hidden bg-[#e6e2d1] bg-[url('/media/auth/mountain-poster.webp')] bg-contain bg-center bg-no-repeat min-[860px]:block">
          <AuthVideo />
        </div>

        <div className="flex max-h-[calc(100dvh-32px)] flex-col justify-center overflow-y-auto px-6 pt-12 pb-7 min-[860px]:max-h-none min-[860px]:px-12 min-[860px]:py-10">
          <div className="mx-auto w-full max-w-[360px]">{children}</div>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label={t.close}
          className="absolute top-3 right-3 grid size-9 place-items-center rounded-full text-[22px] leading-none opacity-70 transition-[opacity,background-color] hover:bg-[var(--color-surface)] hover:opacity-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)]"
        >
          <span aria-hidden>×</span>
        </button>
      </div>
    </dialog>
  );
}
