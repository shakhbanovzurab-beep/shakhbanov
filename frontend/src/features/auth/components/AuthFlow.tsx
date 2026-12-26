"use client";

import { useCallback, useState } from "react";

import { startWithEmail, type OAuthResult } from "@/features/auth/api/client";
import { CodeStep } from "@/features/auth/components/CodeStep";
import { ConsentStep } from "@/features/auth/components/ConsentStep";
import { EmailStep, type SentTo } from "@/features/auth/components/EmailStep";
import { LinkStep } from "@/features/auth/components/LinkStep";
import { OAuthButtons } from "@/features/auth/components/OAuthButtons";
import { TwoFactorStep } from "@/features/auth/components/TwoFactorStep";
import { providerName } from "@/features/auth/lib/oauth";
import { finishSignIn } from "@/features/auth/lib/welcome";
import type { Locale } from "@/shared/api/types";
import type { OAuthProvider } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

/**
 * С какого шага открывается форма.
 *
 * Не с почты, когда первый шаг уже пройден в другом месте: ссылка из письма
 * или возврат сервиса упёрлись во второй фактор (challenge уже в cookie),
 * сервис вернул нового читателя, который ставит галочки согласий, или
 * профиль, который ждёт кода из письма (ожидание — тоже в cookie).
 *
 * Второй фактор появляется только у тех, у кого он включён: форма,
 * спрашивающая его у всех подряд, рассказывала бы, у кого он есть.
 */
export type AuthStart =
  | { kind: "email" }
  | { kind: "mfa" }
  | { kind: "link"; provider: string }
  | { kind: "consent"; provider: string };

type Step = AuthStart | { kind: "code"; sent: SentTo };

export type AuthFlowProps = {
  next: string;
  locale: Locale;
  /** Публичный ключ виджета Turnstile; пустой — капча не настроена. */
  captchaSiteKey: string;
  start: AuthStart;
  providers: OAuthProvider[];
  /** Код отказа, с которым сервис вернул читателя; null — отказа не было. */
  oauthError: string | null;
};

/**
 * Вход и регистрация одним путём: почта → код → (второй фактор).
 *
 * Адрес и согласия переживают возврат со шага кода к почте: опечатку в
 * адресе исправляют, а не заполняют форму заново.
 */
export function AuthFlow({
  next,
  locale,
  captchaSiteKey,
  start,
  providers,
  oauthError,
}: AuthFlowProps) {
  // Только начальный шаг: дальше форму ведёт читатель, а не адрес страницы.
  const [step, setStep] = useState<Step>(() => start);
  const [last, setLast] = useState<SentTo | null>(null);
  const [mfaError, setMfaError] = useState<string | null>(null);

  const sent = useCallback((value: SentTo) => {
    setLast(value);
    setStep({ kind: "code", sent: value });
  }, []);

  const outcome = (result: OAuthResult) => {
    if (result.status === "signed_in") finishSignIn(next, result.registered);
    else setStep({ kind: result.status, provider: result.provider });
  };
  const nameOf = (key: string) =>
    providerName(key, providers.find((item) => item.key === key)?.title ?? key, getDictionary(locale));

  if (step.kind === "mfa") {
    return (
      <div key="mfa" className="auth-step">
        <TwoFactorStep locale={locale} onSuccess={() => finishSignIn(next, false)} onError={setMfaError} />
        {mfaError === null ? null : (
          <p role="alert" className="m-0 mt-3 text-[13px] text-[var(--color-danger)]">
            {mfaError}
          </p>
        )}
      </div>
    );
  }

  if (step.kind === "consent") {
    return (
      <div key="consent" className="auth-step">
        <ConsentStep
          locale={locale}
          providerName={nameOf(step.provider)}
          onOutcome={outcome}
          onRestart={() => setStep({ kind: "email" })}
        />
      </div>
    );
  }

  if (step.kind === "link") {
    return (
      <div key="link" className="auth-step">
        <LinkStep
          locale={locale}
          providerName={nameOf(step.provider)}
          onDone={(registered) => finishSignIn(next, registered)}
          onRestart={() => setStep({ kind: "email" })}
        />
      </div>
    );
  }

  if (step.kind === "code") {
    const { email, marketing } = step.sent;
    const resend = async (captchaToken: string) => {
      await startWithEmail({
        email,
        accepted_terms: true,
        marketing_consent: marketing,
        captcha_token: captchaToken,
      });
    };
    return (
      <div key="code" className="auth-step">
        <CodeStep
          email={email}
          locale={locale}
          captchaSiteKey={captchaSiteKey}
          onDone={(registered) => finishSignIn(next, registered)}
          onSecondFactor={() => setStep({ kind: "mfa" })}
          onResend={resend}
          onOtherEmail={() => setStep({ kind: "email" })}
        />
      </div>
    );
  }

  return (
    <div key="email" className="auth-step">
      <EmailStep locale={locale} captchaSiteKey={captchaSiteKey} initial={last} onSent={sent}>
        <OAuthButtons
          providers={providers}
          locale={locale}
          next={next}
          error={oauthError}
          onOutcome={outcome}
          onSecondFactor={() => setStep({ kind: "mfa" })}
        />
      </EmailStep>
    </div>
  );
}
