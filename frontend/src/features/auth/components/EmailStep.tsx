"use client";

import { useState, useTransition, type ReactNode } from "react";

import { startWithEmail } from "@/features/auth/api/client";
import { AUTH_TITLE_ID } from "@/features/auth/components/AuthDialog";
import { ConsentText } from "@/features/auth/components/ConsentCheckbox";
import { ConsentFields } from "@/features/auth/components/ConsentFields";
import { TurnstileWidget } from "@/features/auth/components/TurnstileWidget";
import { legalTarget } from "@/features/legal/lib/model";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Действие токена капчи; его же ожидает сервер (turnstile.ACTION_AUTH). */
const CAPTCHA_ACTION = "auth";
const ERROR_ID = "auth-email-error";

export const FIELD_CLASS =
  "w-full rounded-[14px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-3 text-[16px] outline-none transition-colors placeholder:opacity-45 focus:border-[var(--color-text)] focus-visible:ring-2 focus-visible:ring-[color-mix(in_srgb,var(--color-text)_18%,transparent)]";

export const PRIMARY_CLASS =
  "w-full rounded-full bg-[var(--color-text)] py-3.5 text-[15px] font-bold text-[var(--color-bg)] transition-opacity hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)] disabled:cursor-not-allowed disabled:opacity-40";

/**
 * Ставит курсор в поле адреса, когда шаг появляется, — и при открытии окна, и
 * при возврате со шага кода исправить опечатку.
 */
const focusField = (node: HTMLInputElement | null) => {
  node?.focus();
};

/** Что форма знает об адресе, когда переходит к коду: нужно для повторной отправки. */
export type SentTo = { email: string; marketing: boolean };

type EmailStepProps = {
  locale: Locale;
  /** Публичный ключ виджета Turnstile; пустой — капча не настроена. */
  captchaSiteKey: string;
  /** Адрес и согласия, с которыми читатель вернулся со шага кода. */
  initial: SentTo | null;
  onSent: (sent: SentTo) => void;
  /** Вход через сервисы — сразу под кнопкой «Продолжить с почтой». */
  children?: ReactNode;
};

/**
 * Первый и единственный экран формы: адрес почты.
 *
 * Вход и регистрация не различаются: сервер отвечает одинаково на любой
 * адрес и шлёт код. Согласие на обработку данных поэтому обязательно для
 * всех — форма не знает, новый ли это читатель, — а без него кнопка не
 * нажимается. Рассылка — отдельной галочкой и по желанию: закон не даёт
 * собирать оба согласия одной.
 */
export function EmailStep({ locale, captchaSiteKey, initial, onSent, children }: EmailStepProps) {
  const t = getDictionary(locale);
  const [email, setEmail] = useState(initial?.email ?? "");
  const [accepted, setAccepted] = useState(initial !== null);
  const [marketing, setMarketing] = useState(initial?.marketing ?? false);
  const [captcha, setCaptcha] = useState("");
  // Токен виджета одноразовый: после ответа сервера его берут заново.
  const [captchaAttempt, setCaptchaAttempt] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const captchaPassed = captchaSiteKey === "" || captcha !== "";
  const canSubmit = accepted && captchaPassed && !isPending;

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const address = email.trim();
    startTransition(async () => {
      try {
        await startWithEmail({
          email: address,
          accepted_terms: true,
          marketing_consent: marketing,
          captcha_token: captcha,
        });
        onSent({ email: address, marketing });
      } catch (caught) {
        setCaptcha("");
        setCaptchaAttempt((attempt) => attempt + 1);
        setError(errorMessage(caught, t.authFailed));
      }
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col">
      <h2 id={AUTH_TITLE_ID} className="m-0 text-[26px] leading-[1.15] tracking-[-0.02em] text-balance">
        {t.authTitle}
      </h2>
      <p className="m-0 mt-2 text-[14px] leading-[1.5] opacity-70">{t.authLead}</p>

      <label htmlFor="auth-email" className="mt-6 mb-1.5 text-[13px] font-semibold">
        {t.emailLabel}
      </label>
      <input
        ref={focusField}
        id="auth-email"
        data-autofocus
        name="email"
        type="email"
        required
        autoComplete="email"
        autoCapitalize="none"
        spellCheck={false}
        value={email}
        onChange={(event) => setEmail(event.target.value)}
        placeholder="you@example.com"
        aria-invalid={error === null ? undefined : true}
        aria-describedby={error === null ? undefined : ERROR_ID}
        className={FIELD_CLASS}
      />

      <ConsentFields
        className="mt-3.5"
        locale={locale}
        accepted={accepted}
        onAccepted={setAccepted}
        marketing={marketing}
        onMarketing={setMarketing}
      />

      {captchaSiteKey === "" ? null : (
        <div className="mt-3.5 flex justify-center">
          <TurnstileWidget
            siteKey={captchaSiteKey}
            action={CAPTCHA_ACTION}
            locale={locale}
            onToken={setCaptcha}
            resetKey={captchaAttempt}
          />
        </div>
      )}

      <button type="submit" disabled={!canSubmit} aria-busy={isPending} className={`mt-4 ${PRIMARY_CLASS}`}>
        {t.authContinue}
      </button>

      {error === null ? null : (
        <p id={ERROR_ID} role="alert" className="m-0 mt-3 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
      )}

      {children}

      <p className="m-0 mt-4 text-[12px] leading-[1.5] opacity-60">
        <ConsentText
          template={t.authLegal}
          links={{
            offer: { ...legalTarget("offer", locale), label: t.authOfferLink },
            privacy: { ...legalTarget("privacy", locale), label: t.authPrivacyLink },
          }}
        />
      </p>
    </form>
  );
}
