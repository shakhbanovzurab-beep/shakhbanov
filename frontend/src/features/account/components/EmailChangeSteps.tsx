"use client";

import type { Locale } from "@/shared/api/types";
import type { PendingEmailChange } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDateTime } from "@/shared/lib/format";

import { OwnershipCode } from "./OwnershipCode";

/** Экраны смены почты. Шаги, запросы и ошибки живут в `EmailChange`. */

const FIELD =
  "w-full rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-[13px] text-[15px] outline-none focus:border-[var(--color-accent)]";

/** Ожидание кода с нового адреса: подтвердить, прислать заново или отменить смену. */
export function PendingStep({
  locale,
  pending,
  code,
  setCode,
  isBusy,
  onConfirm,
  onResend,
  onCancel,
}: {
  locale: Locale;
  pending: PendingEmailChange;
  code: string;
  setCode: (code: string) => void;
  isBusy: boolean;
  onConfirm: () => Promise<void>;
  onResend: () => Promise<void>;
  onCancel: () => Promise<void>;
}) {
  const t = getDictionary(locale);
  return (
    <div className="mt-3.5">
      <p className="m-0 text-[14px] leading-[1.6] opacity-80">
        {t.emailPendingLead} <b>{pending.new_email}</b>.{" "}
        {t.emailPendingUntil} {formatDateTime(pending.expires_at, locale)}.
      </p>
      <div className="mt-3.5 flex flex-wrap items-end gap-2.5">
        <label className="block">
          <span className="mb-1.5 block text-[13px] opacity-74">{t.emailCode}</span>
          <input
            value={code}
            onChange={(event) => setCode(event.target.value)}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={16}
            className={`${FIELD} w-[180px]`}
          />
        </label>
        <button
          type="button"
          onClick={onConfirm}
          disabled={isBusy || code.trim().length < 4}
          className="lift inline-flex rounded-full bg-[var(--color-accent)] px-6 py-[13px] text-[15px] font-bold text-[var(--color-on-accent)] disabled:opacity-60"
        >
          {t.emailConfirm}
        </button>
        <button
          type="button"
          onClick={onResend}
          disabled={isBusy || pending.sends_left <= 0}
          className="lift inline-flex rounded-full border border-[var(--color-divider)] px-5 py-[13px] text-[14px] font-bold hover:bg-[var(--color-surface)] disabled:opacity-50"
        >
          {t.emailResend}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={isBusy}
          className="lift inline-flex rounded-full px-4 py-[13px] text-[14px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-surface)] disabled:opacity-60"
        >
          {t.emailCancel}
        </button>
      </div>
    </div>
  );
}

/** Новый адрес и доказательство владения аккаунтом: код на прежний адрес. */
export function FormStep({
  locale,
  email,
  setEmail,
  secret,
  setSecret,
  codeSent,
  isBusy,
  onSendCode,
  onStart,
  onCancel,
}: {
  locale: Locale;
  email: string;
  setEmail: (email: string) => void;
  secret: string;
  setSecret: (secret: string) => void;
  codeSent: boolean;
  isBusy: boolean;
  onSendCode: () => void;
  onStart: () => Promise<void>;
  onCancel: () => void;
}) {
  const t = getDictionary(locale);
  return (
    <div className="mt-3.5 flex flex-col gap-2.5">
      <label className="block max-w-[360px]">
        <span className="mb-1.5 block text-[13px] opacity-74">{t.emailNew}</span>
        <input
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          type="email"
          autoComplete="email"
          className={FIELD}
        />
      </label>
      <OwnershipCode
        locale={locale}
        hint={t.emailOwnCodeHint}
        codeSent={codeSent}
        code={secret}
        onCode={setSecret}
        onSend={onSendCode}
        isBusy={isBusy}
      />
      <div className="mt-1 flex flex-wrap gap-2.5">
        <button
          type="button"
          onClick={onStart}
          disabled={isBusy || !email.includes("@") || secret.length === 0}
          className="lift inline-flex rounded-full bg-[var(--color-accent)] px-6 py-[13px] text-[15px] font-bold text-[var(--color-on-accent)] disabled:opacity-60"
        >
          {t.emailStart}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="lift inline-flex rounded-full border border-[var(--color-divider)] px-5 py-[13px] text-[15px] font-bold hover:bg-[var(--color-surface)]"
        >
          {t.cancel}
        </button>
      </div>
    </div>
  );
}
