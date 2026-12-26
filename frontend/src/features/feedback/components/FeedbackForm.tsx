"use client";

import { useState, useTransition } from "react";

import {
  ConsentCheckbox,
  ConsentText,
} from "@/features/auth/components/ConsentCheckbox";
import { TurnstileWidget } from "@/features/auth/components/TurnstileWidget";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { legalTarget } from "@/features/legal/lib/model";

type FeedbackFormProps = {
  locale: Locale;
  /** Публичный ключ виджета Turnstile; пустой — проверка не настроена. */
  captchaSiteKey: string;
};

/** Действие токена; его же ожидает сервер (turnstile.ACTION_FEEDBACK). */
const CAPTCHA_ACTION = "feedback";

const FIELD_CLASS =
  "w-full rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-5 py-3.5 text-[16px] outline-none focus:border-[var(--color-accent)]";
const LABEL_CLASS = "mb-2 block text-[12px] tracking-[0.16em] uppercase opacity-64";

/**
 * Форма «Есть вопрос».
 *
 * Отправленная форма не очищается, а сменяется распиской: человек, написавший
 * длинный вопрос, должен видеть подтверждение, а не пустые поля, по которым
 * не понять, ушло что-нибудь или нет.
 *
 * Виджет проверки поднимается при первом касании формы, а не при загрузке
 * страницы: он тянет сторонний скрипт Cloudflare, и платить им за отрисовку
 * страницы, которую многие просто читают, незачем.
 */
export function FeedbackForm({ locale, captchaSiteKey }: FeedbackFormProps) {
  const t = getDictionary(locale);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [body, setBody] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [engaged, setEngaged] = useState(false);
  const [captchaToken, setCaptchaToken] = useState("");
  // Токен одноразовый: после отказа сервера проверку проходят заново, иначе
  // повторная отправка уйдёт с уже потраченным значением.
  const [captchaAttempt, setCaptchaAttempt] = useState(0);
  const [failed, setFailed] = useState(false);
  const [sent, setSent] = useState(false);
  const [isPending, startTransition] = useTransition();

  const needsCaptcha = captchaSiteKey !== "";
  const canSubmit =
    !isPending && accepted && (!needsCaptcha || captchaToken !== "");

  const links = {
    privacy: {
      ...legalTarget("privacy", locale),
      label: t.legalPrivacyIn,
    },
    consent: {
      ...legalTarget("consent", locale),
      label: t.legalConsentShort,
    },
  };

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFailed(false);

    startTransition(async () => {
      const response = await fetch("/api/v1/feedback/questions", {
        method: "POST",
        // Язык уходит заголовком: иначе сервер угадывал бы его по
        // Accept-Language и прислал бы расписку не на том языке, на котором
        // читатель заполнял форму.
        headers: { "Content-Type": "application/json", "X-Locale": locale },
        body: JSON.stringify({
          name,
          email,
          body,
          accepted_privacy: true,
          captcha_token: captchaToken || null,
        }),
      });

      if (!response.ok) {
        setCaptchaToken("");
        setCaptchaAttempt((attempt) => attempt + 1);
        setFailed(true);
        return;
      }
      setSent(true);
    });
  };

  if (sent) {
    return (
      <div
        role="status"
        className="rounded-[26px] border border-[var(--color-divider)] bg-[var(--color-surface)] px-7 py-8"
      >
        <h2 className="m-0 mb-3 text-[22px] leading-[1.25] tracking-[-0.02em]">
          {t.feedbackSentTitle}
        </h2>
        <p className="m-0 text-[16px] leading-[1.65] opacity-78">{t.feedbackSentLead}</p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} onFocus={() => setEngaged(true)} className="flex flex-col gap-5">
      <div>
        <label htmlFor="feedback-name" className={LABEL_CLASS}>
          {t.feedbackName}
        </label>
        <input
          id="feedback-name"
          name="name"
          type="text"
          required
          minLength={2}
          maxLength={120}
          autoComplete="name"
          placeholder={t.feedbackNamePlaceholder}
          value={name}
          onChange={(event) => setName(event.target.value)}
          className={FIELD_CLASS}
        />
      </div>

      <div>
        <label htmlFor="feedback-email" className={LABEL_CLASS}>
          {t.feedbackEmail}
        </label>
        <input
          id="feedback-email"
          name="email"
          type="email"
          required
          autoComplete="email"
          placeholder="you@mail.com"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className={FIELD_CLASS}
        />
      </div>

      <div>
        <label htmlFor="feedback-body" className={LABEL_CLASS}>
          {t.feedbackMessage}
        </label>
        <textarea
          id="feedback-body"
          name="body"
          required
          rows={7}
          maxLength={4000}
          placeholder={t.feedbackMessagePlaceholder}
          value={body}
          onChange={(event) => setBody(event.target.value)}
          className={`${FIELD_CLASS} resize-y leading-[1.6]`}
        />
      </div>

      <div className="flex flex-col gap-2">
        <ConsentCheckbox name="accepted_privacy" checked={accepted} onChange={setAccepted} required>
          <ConsentText template={t.feedbackConsent} links={links} />
        </ConsentCheckbox>
        <p className="m-0 text-[12px] leading-[1.45] opacity-64">
          <ConsentText template={t.feedbackPrivacy} links={links} />
        </p>
      </div>

      {needsCaptcha && engaged ? (
        <TurnstileWidget
          siteKey={captchaSiteKey}
          action={CAPTCHA_ACTION}
          locale={locale}
          onToken={setCaptchaToken}
          resetKey={captchaAttempt}
        />
      ) : null}

      <div className="flex flex-wrap items-center gap-4">
        <button
          type="submit"
          disabled={!canSubmit}
          className="lift rounded-full bg-[var(--color-accent)] px-8 py-3.5 text-[16px] font-bold text-[var(--color-on-accent)] disabled:opacity-50"
        >
          {isPending ? t.feedbackSending : t.feedbackSubmit}
        </button>
        <p className="m-0 max-w-[38ch] text-[13px] leading-[1.5] opacity-60">{t.feedbackNote}</p>
      </div>

      <p aria-live="polite" className="m-0 text-[14px] text-[var(--color-accent-700)]">
        {failed ? t.feedbackError : ""}
      </p>
    </form>
  );
}
