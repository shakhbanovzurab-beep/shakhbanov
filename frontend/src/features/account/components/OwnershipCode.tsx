"use client";

import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

const FIELD =
  "w-full rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-[13px] text-[15px] outline-none focus:border-[var(--color-accent)]";

/**
 * Подтверждение владения аккаунтом кодом на текущий адрес.
 *
 * Одно на смену почты и удаление аккаунта. Пароля форма больше не
 * спрашивает ни у кого: вход идёт по коду из письма, и тот же код
 * подтверждает необратимое действие — иначе читатель, давно забывший
 * пароль, не смог бы ни сменить адрес, ни удалить аккаунт.
 */
export function OwnershipCode({
  locale,
  hint,
  codeSent,
  code,
  onCode,
  onSend,
  isBusy,
}: {
  locale: Locale;
  /** Зачем код: у смены почты и удаления разные слова. */
  hint: string;
  codeSent: boolean;
  code: string;
  onCode: (value: string) => void;
  onSend: () => void;
  isBusy: boolean;
}) {
  const t = getDictionary(locale);
  return (
    <div className="max-w-[420px]">
      <p className="m-0 mb-2 text-[13px] leading-[1.6] opacity-70">{hint}</p>
      {codeSent ? (
        <label className="block max-w-[220px]">
          <span className="mb-1.5 block text-[13px] opacity-74">{t.emailOwnCode}</span>
          <input
            value={code}
            onChange={(event) => onCode(event.target.value)}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={16}
            className={FIELD}
          />
        </label>
      ) : (
        <button
          type="button"
          onClick={onSend}
          disabled={isBusy}
          className="lift inline-flex rounded-full border border-[var(--color-divider)] px-5 py-2.5 text-[14px] font-bold hover:bg-[var(--color-surface)] disabled:opacity-60"
        >
          {t.emailSendOwnCode}
        </button>
      )}
    </div>
  );
}
