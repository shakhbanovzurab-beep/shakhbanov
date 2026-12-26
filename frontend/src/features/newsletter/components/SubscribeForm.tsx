"use client";

import { useState, useTransition } from "react";

import { ConsentText } from "@/features/auth/components/ConsentCheckbox";
import { TurnstileWidget } from "@/features/auth/components/TurnstileWidget";
import { legalTarget } from "@/features/legal/lib/model";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

type SubscribeFormProps = {
  labels: { kicker: string; title: string; lead: string; note: string; action: string };
  errorText?: string;
  /** Ключ виджета «я не робот»; пустой отключает проверку. */
  captchaSiteKey?: string;
  locale: Locale;
};

/** Действие токена: сервер сверяет его и не примет токен с другой формы. */
const CAPTCHA_ACTION = "newsletter";

/**
 * Левая половина блока «Письмо из лаборатории».
 *
 * Фон и радиус задаёт секция-обёртка: блок делит скруглённую поверхность с
 * карточкой автора справа, поэтому своей подложки у него нет.
 *
 * Виджет проверки появляется не сразу, а при первом касании поля. Он тянет
 * сторонний скрипт Cloudflare, а форма стоит на главной странице: грузить его
 * каждому читателю ради подписки, которую оформляют единицы, значит платить
 * за неё критическим путём отрисовки самой посещаемой страницы сайта.
 */
export function SubscribeForm({
  labels,
  errorText,
  captchaSiteKey = "",
  locale,
}: SubscribeFormProps) {
  const [status, setStatus] = useState<"idle" | "sent" | "error">("idle");
  const [isPending, startTransition] = useTransition();
  const [engaged, setEngaged] = useState(false);
  const [captchaToken, setCaptchaToken] = useState("");
  const [captchaAttempt, setCaptchaAttempt] = useState(0);

  const t = getDictionary(locale);
  const needsCaptcha = captchaSiteKey !== "";

  const submit = (formData: FormData) => {
    startTransition(async () => {
      // Язык подписки — язык страницы: на нём придёт и письмо подтверждения.
      const response = await fetch(`/api/v1/newsletter/subscribe?locale=${locale}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: formData.get("email"),
          source: "home",
          captcha_token: captchaToken || null,
        }),
      });
      if (!response.ok) {
        // Токен одноразовый: после отказа проверку нужно пройти заново,
        // иначе повторная отправка уйдёт с уже потраченным значением.
        setCaptchaAttempt((value) => value + 1);
        setCaptchaToken("");
      }
      setStatus(response.ok ? "sent" : "error");
    });
  };

  const notice = status === "error" ? (errorText ?? labels.note) : labels.note;
  const blocked = isPending || status === "sent" || (needsCaptcha && captchaToken === "");

  return (
    <div className="px-12 py-[52px] @max-[760px]/app:px-5 @max-[760px]/app:py-7">
      <p className="mb-5 text-[12px] tracking-[0.2em] uppercase opacity-64">{labels.kicker}</p>
      <h2 className="m-0 max-w-[18ch] font-[family-name:var(--font-heading)] text-[38px] leading-[1.06] tracking-[-0.03em] @max-[900px]/app:text-[clamp(28px,8cqw,40px)]">
        {labels.title}
      </h2>
      <p className="mt-[18px] mb-7 max-w-[44ch] text-[17px] leading-[1.6] opacity-78">
        {labels.lead}
      </p>

      <form action={submit} className="flex max-w-[460px] flex-wrap gap-2.5">
        <input
          name="email"
          type="email"
          required
          placeholder="you@mail.com"
          aria-label={t.emailLabel}
          onFocus={() => setEngaged(true)}
          className="min-w-[200px] flex-1 rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-5 py-3.5 text-[16px] outline-none focus:border-[var(--color-accent)]"
        />
        <button
          type="submit"
          disabled={blocked}
          className="lift rounded-full bg-[var(--color-accent)] px-7 py-3.5 text-[16px] font-bold whitespace-nowrap text-[var(--color-on-accent)] disabled:opacity-50"
        >
          {labels.action}
        </button>
        {needsCaptcha && engaged ? (
          <div className="w-full">
            <TurnstileWidget
              siteKey={captchaSiteKey}
              action={CAPTCHA_ACTION}
              locale={locale}
              onToken={setCaptchaToken}
              resetKey={captchaAttempt}
            />
          </div>
        ) : null}
      </form>

      {/* Согласие на рассылку даётся самой подпиской и подтверждается ссылкой
          из письма; галочка здесь повторила бы то же действие. Строка
          называет его и ведёт к тексту согласия. */}
      <p className="mt-3.5 mb-0 text-[13px] opacity-60">
        <ConsentText
          template={t.newsletterConsent}
          links={{ consent: { ...legalTarget("newsletter", locale), label: t.legalConsentShort } }}
        />
      </p>
      <p aria-live="polite" className="mt-1.5 text-[13px] opacity-60">
        {notice}
      </p>
    </div>
  );
}
