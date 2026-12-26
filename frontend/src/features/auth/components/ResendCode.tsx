"use client";

import { useEffect, useState, useTransition } from "react";

import { TurnstileWidget } from "@/features/auth/components/TurnstileWidget";
import { ApiError, errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Пауза между письмами: столько обычно идёт письмо, и столько не стоит торопить. */
export const RESEND_COOLDOWN_S = 60;
const CAPTCHA_ACTION = "auth";

type ResendCodeProps = {
  locale: Locale;
  captchaSiteKey: string;
  /** Отправляет письмо заново с новым токеном капчи. */
  onResend: (captchaToken: string) => Promise<void>;
};

/**
 * Повторная отправка кода с паузой.
 *
 * Первая минута — обратный отсчёт: письмо, скорее всего, уже в пути, и
 * второе только запутало бы, какой из кодов верный. Капча появляется
 * только когда отправить снова уже можно: каждое письмо — та же ручка, что
 * и первое, и она не должна становиться способом слать письма на чужой
 * адрес без проверки.
 */
export function ResendCode({ locale, captchaSiteKey, onResend }: ResendCodeProps) {
  const t = getDictionary(locale);
  const [secondsLeft, setSecondsLeft] = useState(RESEND_COOLDOWN_S);
  const [captcha, setCaptcha] = useState("");
  const [captchaAttempt, setCaptchaAttempt] = useState(0);
  const [result, setResult] = useState<{ text: string; failed: boolean } | null>(null);
  const [isPending, startTransition] = useTransition();

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const timer = window.setTimeout(() => setSecondsLeft((value) => value - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [secondsLeft]);

  const resend = () => {
    setResult(null);
    startTransition(async () => {
      try {
        await onResend(captcha);
        setSecondsLeft(RESEND_COOLDOWN_S);
        setResult({ text: t.codeResent, failed: false });
      } catch (caught) {
        // Сервер сам говорит, сколько ждать: его счётчик главнее нашего.
        if (caught instanceof ApiError && caught.retryAfter !== null) setSecondsLeft(caught.retryAfter);
        setResult({ text: errorMessage(caught, t.authFailed), failed: true });
      } finally {
        setCaptcha("");
        setCaptchaAttempt((attempt) => attempt + 1);
      }
    });
  };

  const ready = secondsLeft <= 0;

  return (
    <div className="mt-5 flex flex-col items-center gap-2 text-[13px]">
      {ready ? null : (
        <p className="m-0 opacity-60 tabular-nums">
          {t.codeResendIn.replace("{seconds}", String(secondsLeft))}
        </p>
      )}
      {ready && captchaSiteKey !== "" ? (
        <TurnstileWidget
          siteKey={captchaSiteKey}
          action={CAPTCHA_ACTION}
          locale={locale}
          onToken={setCaptcha}
          resetKey={captchaAttempt}
        />
      ) : null}
      {ready ? (
        <button
          type="button"
          onClick={resend}
          disabled={isPending || (captchaSiteKey !== "" && captcha === "")}
          className="font-semibold underline underline-offset-4 disabled:cursor-not-allowed disabled:no-underline disabled:opacity-50"
        >
          {t.codeResend}
        </button>
      ) : null}
      {result === null ? null : (
        <p
          role={result.failed ? "alert" : "status"}
          className={`m-0 ${result.failed ? "text-[var(--color-danger)]" : "opacity-70"}`}
        >
          {result.text}
        </p>
      )}
    </div>
  );
}
