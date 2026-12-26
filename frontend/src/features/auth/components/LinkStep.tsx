"use client";

import { useState, useTransition } from "react";

import { confirmOAuthLink } from "@/features/auth/api/client";
import { AUTH_TITLE_ID } from "@/features/auth/components/AuthDialog";
import { FIELD_CLASS } from "@/features/auth/components/EmailStep";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

const CODE_LENGTH = 6;
const DIGITS_ONLY = /\D/g;
const HINT_ID = "auth-link-hint";
const ERROR_ID = "auth-link-error";

/** Ставит курсор в поле, когда шаг появляется после возврата от сервиса. */
const focusField = (node: HTMLInputElement | null) => {
  node?.focus();
};

type LinkStepProps = {
  locale: Locale;
  /** Название сервиса на языке формы: «Яндекс», «VK ID». */
  providerName: string;
  /** Код верен: `registered` — он же подтвердил почту нового аккаунта. */
  onDone: (registered: boolean) => void;
  /** Читатель передумал подключать сервис и входит по почте. */
  onRestart: () => void;
};

/**
 * Подтверждение подключения сервиса кодом из письма.
 *
 * Сюда приводит сервис, чья почта совпала с адресом аккаунта на сайте или
 * которую сервис не подтверждал. Аккаунт не отдаётся по одному совпадению
 * адреса: код из письма доказывает, что ящиком владеет тот же человек.
 * Код уходит туда же, куда и код входа, поэтому адрес здесь не показывается —
 * его знает только сервер, а в адресной строке ему не место.
 */
export function LinkStep({ locale, providerName, onDone, onRestart }: LinkStepProps) {
  const t = getDictionary(locale);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const send = (value: string) => {
    setError(null);
    startTransition(async () => {
      try {
        const result = await confirmOAuthLink(value);
        onDone(result.registered === true);
      } catch (caught) {
        setError(errorMessage(caught, t.codeFailed));
      }
    });
  };

  const change = (event: React.ChangeEvent<HTMLInputElement>) => {
    const value = event.target.value.replace(DIGITS_ONLY, "").slice(0, CODE_LENGTH);
    setCode(value);
    if (value.length === CODE_LENGTH && !isPending) send(value);
  };

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (code.length === CODE_LENGTH) send(code);
  };

  return (
    <form onSubmit={submit} className="flex flex-col">
      <h2 id={AUTH_TITLE_ID} className="m-0 text-[26px] leading-[1.15] tracking-[-0.02em]">
        {t.oauthLinkTitle}
      </h2>
      <p id={HINT_ID} className="m-0 mt-2 text-[14px] leading-[1.5] opacity-70">
        {t.oauthLinkLead} <span translate="no" className="font-semibold">
          {providerName}
        </span>.
      </p>
      <button
        type="button"
        onClick={onRestart}
        className="mt-1 self-start text-[13px] font-semibold underline underline-offset-4"
      >
        {t.oauthLinkRestart}
      </button>

      <label htmlFor="auth-link-code" className="mt-6 mb-1.5 text-[13px] font-semibold">
        {t.codeLabel}
      </label>
      <input
        ref={focusField}
        id="auth-link-code"
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        spellCheck={false}
        pattern="\d{6}"
        required
        maxLength={CODE_LENGTH}
        value={code}
        onChange={change}
        placeholder="000000"
        aria-busy={isPending}
        aria-invalid={error === null ? undefined : true}
        aria-describedby={error === null ? HINT_ID : `${HINT_ID} ${ERROR_ID}`}
        className={`${FIELD_CLASS} text-center text-[22px] font-bold tracking-[0.4em] tabular-nums`}
      />

      {error === null ? null : (
        <p id={ERROR_ID} role="alert" className="m-0 mt-3 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
      )}
    </form>
  );
}
