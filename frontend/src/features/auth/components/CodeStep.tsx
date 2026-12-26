"use client";

import { useState, useTransition } from "react";

import { consumeCode } from "@/features/auth/api/client";
import { AUTH_TITLE_ID } from "@/features/auth/components/AuthDialog";
import { FIELD_CLASS } from "@/features/auth/components/EmailStep";
import { ResendCode } from "@/features/auth/components/ResendCode";
import { ApiError, errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

const CODE_LENGTH = 6;
const DIGITS_ONLY = /\D/g;
const HINT_ID = "auth-code-hint";
const ERROR_ID = "auth-code-error";

/**
 * Переводит фокус в поле, когда шаг появляется.
 *
 * Кнопка, с которой читатель сюда попал, к этому моменту размонтирована, и
 * фокус ушёл бы на body. Куда ушло письмо, поле называет само: подсказка
 * связана с ним через `aria-describedby` и читается вместе с подписью.
 */
const focusField = (node: HTMLInputElement | null) => {
  node?.focus();
};

type CodeStepProps = {
  email: string;
  locale: Locale;
  captchaSiteKey: string;
  /** Код верен: `registered` — он завершил регистрацию нового аккаунта. */
  onDone: (registered: boolean) => void;
  /**
   * Код верен, но у аккаунта включён второй фактор.
   *
   * Не ошибка, а следующий шаг того же входа: форма ведёт дальше, а не
   * показывает красную строку.
   */
  onSecondFactor: () => void;
  onResend: (captchaToken: string) => Promise<void>;
  /** Вернуться к адресу: опечатка в почте — частая причина «код не пришёл». */
  onOtherEmail: () => void;
};

/**
 * Ввод кода из письма.
 *
 * Шесть цифр — и форма отправляется сама: читатель переносит код из почты и
 * не должен искать кнопку. Кнопки «Продолжить» поэтому нет — она ничего не
 * делала сверх того, что уже случилось само, и только обещала лишний шаг.
 * Enter в поле по-прежнему отправляет форму: у формы с одним полем это
 * неявная отправка браузера, кнопка для неё не нужна.
 */
export function CodeStep({
  email,
  locale,
  captchaSiteKey,
  onDone,
  onSecondFactor,
  onResend,
  onOtherEmail,
}: CodeStepProps) {
  const t = getDictionary(locale);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const send = (value: string) => {
    setError(null);
    startTransition(async () => {
      try {
        const result = await consumeCode(email, value);
        onDone(result.registered === true);
      } catch (caught) {
        if (caught instanceof ApiError && caught.code === "mfa_required") {
          onSecondFactor();
          return;
        }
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
        {t.codeTitle}
      </h2>
      <p id={HINT_ID} className="m-0 mt-2 text-[14px] leading-[1.5] opacity-70">
        {t.codeSentTo}
        <span className="block font-semibold [overflow-wrap:anywhere]">{email}</span>
      </p>
      <button
        type="button"
        onClick={onOtherEmail}
        className="mt-1 self-start text-[13px] font-semibold underline underline-offset-4"
      >
        {t.codeOtherEmail}
      </button>

      <label htmlFor="auth-code" className="mt-6 mb-1.5 text-[13px] font-semibold">
        {t.codeLabel}
      </label>
      <input
        ref={focusField}
        id="auth-code"
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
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

      <ResendCode locale={locale} captchaSiteKey={captchaSiteKey} onResend={onResend} />
    </form>
  );
}
