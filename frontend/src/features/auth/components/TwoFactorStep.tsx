"use client";

import { useState, useTransition } from "react";

import { AUTH_TITLE_ID } from "@/features/auth/components/AuthDialog";
import { FIELD_CLASS, PRIMARY_CLASS } from "@/features/auth/components/EmailStep";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Шести цифр хватает коду приложения; резервный длиннее и с дефисом. */
const MIN_LENGTH = 6;
const MAX_LENGTH = 16;

/**
 * Переводит фокус на заголовок шага, когда тот появляется.
 *
 * Кнопка, с которой читатель сюда попал, к этому моменту размонтирована, и
 * фокус ушёл бы на body: с клавиатуры пришлось бы идти к полю с начала
 * страницы.
 */
const focusStep = (node: HTMLDivElement | null) => {
  node?.focus();
};

/**
 * Второй шаг входа: код из приложения-аутентификатора.
 *
 * Настроить второй фактор в кабинете больше нельзя, но сервер оставил его
 * тем, у кого он был включён, — и этот шаг остаётся в форме входа ради них.
 *
 * Поле одно на оба вида кода — из приложения и резервный. Читатель, у
 * которого нет телефона под рукой, не должен искать вторую форму: он вводит
 * то, что у него есть, а различает их сервер.
 *
 * Challenge живёт в httpOnly-cookie и в этот компонент не попадает вовсе:
 * скрипту он не нужен, а недоступное скрипту значение нельзя увести
 * межсайтовым внедрением.
 */
export function TwoFactorStep({
  locale,
  onSuccess,
  onError,
}: {
  locale: Locale;
  onSuccess: () => void;
  /** Сообщение об отказе: показывает его форма строкой под шагом. */
  onError: (message: string) => void;
}) {
  const t = getDictionary(locale);
  const [code, setCode] = useState("");
  const [isPending, startTransition] = useTransition();

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    startTransition(async () => {
      const response = await fetch("/api/v1/auth/2fa", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Locale": locale },
        body: JSON.stringify({ code: code.trim() }),
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => ({}))) as {
          error?: { message?: string };
        };
        onError(body.error?.message ?? t.mfaStepFailed);
        return;
      }
      onSuccess();
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-2.5">
      <div ref={focusStep} tabIndex={-1} className="outline-none">
        <h2 id={AUTH_TITLE_ID} className="m-0 text-[26px] leading-[1.15] tracking-[-0.02em]">
          {t.mfaStepTitle}
        </h2>
        <p className="m-0 mt-2 text-[14px] opacity-70">{t.mfaStepLead}</p>
      </div>

      <input
        name="code"
        inputMode="text"
        autoComplete="one-time-code"
        aria-label={t.mfaCode}
        required
        minLength={MIN_LENGTH}
        maxLength={MAX_LENGTH}
        value={code}
        onChange={(event) => setCode(event.target.value.slice(0, MAX_LENGTH))}
        className={`mt-3 ${FIELD_CLASS} text-center text-[18px] tracking-[0.3em]`}
      />

      <button
        type="submit"
        disabled={isPending || code.trim().length < MIN_LENGTH}
        aria-busy={isPending}
        className={PRIMARY_CLASS}
      >
        {t.mfaStepSubmit}
      </button>

      <p className="m-0 text-center text-[12.5px] leading-[1.5] opacity-64">
        {t.mfaStepBackupHint}
      </p>
    </form>
  );
}
