"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, useTransition } from "react";

import { ConsentText } from "@/features/auth/components/ConsentCheckbox";
import { legalTarget } from "@/features/legal/lib/model";
import { CheckoutError, newAttemptKey, startDonation } from "@/features/payments/api/client";
import { AmountPicker } from "@/features/payments/components/AmountPicker";
import { FIELD, FieldRow } from "@/features/payments/components/FieldRow";
import { HeartIcon, LockIcon } from "@/features/payments/components/icons";
import { goToBank } from "@/features/payments/lib/redirect";
import { fill, formatInteger } from "@/features/payments/lib/money";
import type { PaymentsConfig } from "@/features/payments/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";


type DonationFormProps = { locale: Locale; config: PaymentsConfig };

/**
 * Форма «Поддержать проект».
 *
 * Своя форма до самой оплаты: сумма, почта и пара слов собираются здесь, а
 * к банку читатель уходит только за вводом карты. Карта на этот сайт не
 * попадает никогда — и форма не делает вид, что это не так.
 *
 * Ключ повтора выписывается на попытку: двойной клик уходит с тем же
 * ключом и получает тот же платёж, а после отказа банка ключ меняется, и
 * новая попытка — уже новый платёж.
 */
export function DonationForm({ locale, config }: DonationFormProps) {
  const t = getDictionary(locale);
  const router = useRouter();
  const [preset, setPreset] = useState<number | null>(config.presets_rub[1] ?? null);
  const [custom, setCustom] = useState("");
  const [email, setEmail] = useState("");
  const [comment, setComment] = useState("");
  // Ключ повтора заводится на первую отправку попытки и живёт до отказа.
  const attempt = useRef("");
  const [error, setError] = useState("");
  const [isPending, startTransition] = useTransition();

  const amount = custom ? Number(custom) : (preset ?? 0);
  const inRange = amount >= config.donation_min_rub && amount <= config.donation_max_rub;
  let submitLabel = t.supportChooseAmount;
  if (isPending) submitLabel = t.supportRedirecting;
  else if (inRange) submitLabel = fill(t.supportSubmit, { amount: formatInteger(amount, locale) });
  const links = {
    offer: { ...legalTarget("offer", locale), label: t.supportOffer },
    privacy: { ...legalTarget("privacy", locale), label: t.supportPrivacy },
  };

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!inRange) return;
    setError("");
    attempt.current ||= newAttemptKey();
    startTransition(async () => {
      try {
        const out = await startDonation(
          { amount_rub: amount, email: email.trim() || null, comment: comment.trim() || null },
          attempt.current,
        );
        goToBank(out, router.push);
      } catch (failure) {
        attempt.current = "";
        const known = failure instanceof CheckoutError && failure.status !== 502;
        setError(known ? failure.message : t.paymentStartFailed);
      }
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-7" aria-busy={isPending}>
      <AmountPicker
        locale={locale}
        presets={config.presets_rub}
        min={config.donation_min_rub}
        max={config.donation_max_rub}
        preset={custom ? null : preset}
        custom={custom}
        onPreset={(value) => {
          setPreset(value);
          setCustom("");
        }}
        onCustom={setCustom}
      />

      <FieldRow
        id="donation-email"
        label={t.supportEmail}
        hint={config.email_required ? t.supportEmailRequired : t.supportEmailHint}
      >
        <input
          id="donation-email"
          name="email"
          type="email"
          autoComplete="email"
          spellCheck={false}
          required={config.email_required}
          placeholder="you@mail.com"
          aria-labelledby="donation-email-label"
          aria-describedby="donation-email-hint"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className={FIELD}
        />
      </FieldRow>

      <FieldRow id="donation-comment" label={t.supportComment} hint={t.supportOptional}>
        <textarea
          id="donation-comment"
          name="comment"
          rows={3}
          maxLength={500}
          placeholder={t.supportCommentPlaceholder}
          aria-labelledby="donation-comment-label"
          aria-describedby="donation-comment-hint"
          value={comment}
          onChange={(event) => setComment(event.target.value)}
          className={`${FIELD} resize-y leading-[1.6]`}
        />
      </FieldRow>

      <div className="flex flex-col gap-4">
        <button
          type="submit"
          disabled={isPending || !inRange}
          className="lift flex w-full items-center justify-center gap-2.5 rounded-full bg-[var(--color-accent)] px-8 py-4 text-[18px] font-bold text-[var(--color-on-accent)] tabular-nums disabled:opacity-50"
        >
          <HeartIcon className="size-5 opacity-80" />
          {submitLabel}
        </button>
        {/* На широком экране — одной строкой; на телефоне перенос разрешён. */}
        <p className="m-0 flex items-center gap-3 rounded-[18px] bg-[color-mix(in_oklab,var(--color-text)_6%,transparent)] px-5 py-4 text-[14px] leading-[1.5] @min-[640px]/app:whitespace-nowrap">
          <LockIcon className="size-5 flex-none opacity-80" />
          {t.supportSecure}
        </p>
        <p aria-live="polite" className="m-0 text-[14px] text-[var(--color-accent-700)] empty:hidden">
          {error}
        </p>
        <p className="m-0 text-[14px] leading-[1.55] opacity-80">
          <span className="block">{t.supportVoluntary}</span>
          <ConsentText template={t.supportTerms} links={links} />
        </p>
      </div>
    </form>
  );
}
