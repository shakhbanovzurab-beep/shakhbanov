"use client";

import { useState, useTransition } from "react";

import { oauthSignup, type OAuthResult } from "@/features/auth/api/client";
import { AUTH_TITLE_ID } from "@/features/auth/components/AuthDialog";
import { ConsentFields } from "@/features/auth/components/ConsentFields";
import { PRIMARY_CLASS } from "@/features/auth/components/EmailStep";
import { oauthErrorMessage } from "@/features/auth/lib/oauth";
import { ApiError, errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

const ERROR_ID = "auth-consent-error";

/** Фокус на заголовок шага: кнопка сервиса, с которой пришли, уже исчезла. */
const focusStep = (node: HTMLDivElement | null) => {
  node?.focus();
};

type ConsentStepProps = {
  locale: Locale;
  /** Название сервиса на языке формы: «Яндекс», «VK ID». */
  providerName: string;
  onOutcome: (result: OAuthResult) => void;
  /** Читатель передумал и входит по почте. */
  onRestart: () => void;
};

/**
 * Первый вход через Яндекс или VK ID — это регистрация, и она требует согласий.
 *
 * Аккаунт заводится только после этой формы: обязательная галочка —
 * согласие на обработку персональных данных, вторая — на информационные
 * рассылки, по желанию. Без первой кнопка не нажимается, а сервер без неё
 * аккаунт не заведёт. Профиль, вернувшийся от сервиса, ждёт на сервере в
 * подписанной cookie, поэтому форма знает о нём только название сервиса.
 */
export function ConsentStep({ locale, providerName, onOutcome, onRestart }: ConsentStepProps) {
  const t = getDictionary(locale);
  const [accepted, setAccepted] = useState(false);
  const [marketing, setMarketing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!accepted) return;
    setError(null);
    startTransition(async () => {
      try {
        onOutcome(await oauthSignup(marketing));
      } catch (caught) {
        const known = caught instanceof ApiError && caught.code.startsWith("oauth_");
        setError(known ? oauthErrorMessage(caught.code, t) : errorMessage(caught, t.oauthFailed));
      }
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col">
      <div ref={focusStep} tabIndex={-1} className="outline-none">
        <h2 id={AUTH_TITLE_ID} className="m-0 text-[26px] leading-[1.15] tracking-[-0.02em] text-balance">
          {t.oauthConsentTitle}
        </h2>
        <p className="m-0 mt-2 text-[14px] leading-[1.5] opacity-70">
          {t.oauthConsentLead} <span translate="no" className="font-semibold">{providerName}</span>.
        </p>
      </div>

      <ConsentFields
        className="mt-5"
        locale={locale}
        accepted={accepted}
        onAccepted={setAccepted}
        marketing={marketing}
        onMarketing={setMarketing}
      />

      <button
        type="submit"
        disabled={!accepted || isPending}
        aria-busy={isPending}
        aria-describedby={error === null ? undefined : ERROR_ID}
        className={`mt-4 ${PRIMARY_CLASS}`}
      >
        {t.oauthConsentSubmit}
      </button>

      {error === null ? null : (
        <p id={ERROR_ID} role="alert" className="m-0 mt-3 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
      )}

      <button
        type="button"
        onClick={onRestart}
        className="mt-3 self-center text-[13px] font-semibold underline underline-offset-4"
      >
        {t.oauthLinkRestart}
      </button>
    </form>
  );
}
