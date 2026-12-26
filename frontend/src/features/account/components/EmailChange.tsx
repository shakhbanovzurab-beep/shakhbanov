"use client";

import { useCallback, useState } from "react";

import {
  cancelEmailChange,
  confirmEmailChange,
  requestConfirmCode,
  resendEmailCode,
  startEmailChange,
} from "@/features/account/api/client";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { useToast } from "@/shared/ui/Toaster";

import { FormStep, PendingStep } from "./EmailChangeSteps";

/** Шаги смены адреса. Они и есть состояние формы: три разных экрана. */
type Step = "idle" | "form" | "pending";

/**
 * Смена почты в кабинете.
 *
 * До этого поле «Email» в профиле было `readOnly` и не вело никуда: сменить
 * адрес было нельзя вовсе, а привязка к почте у аккаунта единственная.
 *
 * Порядок шагов продиктован безопасностью, а не удобством. Почта — это ключ
 * от аккаунта: вход по коду идёт на неё же. Поэтому смена подтверждается
 * дважды. Сначала читатель доказывает, что он владелец аккаунта, — кодом на
 * текущий адрес; это отсекает сценарий
 * «угнанная вкладка уводит аккаунт». Потом — кодом на новый адрес, что
 * доказывает владение новым ящиком. Прежний адрес получает письмо на обоих
 * шагах и может отменить смену.
 */
export function EmailChange({
  user,
  locale,
  onChange,
}: {
  user: User;
  locale: Locale;
  onChange: (next: User) => void;
}) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [step, setStep] = useState<Step>(user.pending_email ? "pending" : "idle");
  const [email, setEmail] = useState("");
  const [secret, setSecret] = useState("");
  const [code, setCode] = useState("");
  const [isBusy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [codeSent, setCodeSent] = useState(false);

  const pending = user.pending_email;

  const sendOwnershipCode = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      await requestConfirmCode("change_email");
      setCodeSent(true);
      notify(t.emailOwnCodeSent);
    } catch (caught) {
      setError(errorMessage(caught, t.emailFailed));
    } finally {
      setBusy(false);
    }
  }, [notify, t.emailFailed, t.emailOwnCodeSent]);

  const start = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const started = await startEmailChange(email.trim(), secret.trim());
      onChange({ ...user, pending_email: started });
      setStep("pending");
      setSecret("");
      notify(t.emailCodeSent);
    } catch (caught) {
      setError(errorMessage(caught, t.emailFailed));
    } finally {
      setBusy(false);
    }
  }, [email, notify, onChange, secret, t.emailCodeSent, t.emailFailed, user]);

  const confirm = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await confirmEmailChange(code.trim());
      onChange(updated);
      setStep("idle");
      setCode("");
      notify(t.emailChanged);
    } catch (caught) {
      setError(errorMessage(caught, t.emailFailed));
    } finally {
      setBusy(false);
    }
  }, [code, notify, onChange, t.emailChanged, t.emailFailed]);

  const resend = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      onChange({ ...user, pending_email: await resendEmailCode() });
      notify(t.emailCodeSent);
    } catch (caught) {
      setError(errorMessage(caught, t.emailFailed));
    } finally {
      setBusy(false);
    }
  }, [notify, onChange, t.emailCodeSent, t.emailFailed, user]);

  const cancel = useCallback(async () => {
    setBusy(true);
    try {
      await cancelEmailChange();
      onChange({ ...user, pending_email: null });
      setStep("idle");
      notify(t.emailCancelled);
    } catch (caught) {
      setError(errorMessage(caught, t.emailFailed));
    } finally {
      setBusy(false);
    }
  }, [notify, onChange, t.emailCancelled, t.emailFailed, user]);

  return (
    <div className="mt-[18px] rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-5">
      <div className="flex flex-wrap items-baseline gap-2">
        <h3 className="m-0 text-[16px] font-semibold">Email</h3>
        <span className="text-[14px] opacity-70">{user.email}</span>
        {user.email_verified ? null : (
          <span className="rounded-full bg-[var(--color-accent-2-200)] px-2.5 py-0.5 text-[12px] font-bold text-[var(--color-accent-2-900)]">
            {t.emailUnverified}
          </span>
        )}
      </div>

      {step === "pending" && pending ? (
        <PendingStep
          locale={locale}
          pending={pending}
          code={code}
          setCode={setCode}
          isBusy={isBusy}
          onConfirm={confirm}
          onResend={resend}
          onCancel={cancel}
        />
      ) : null}

      {step === "form" ? (
        <FormStep
          locale={locale}
          email={email}
          setEmail={setEmail}
          secret={secret}
          setSecret={setSecret}
          codeSent={codeSent}
          isBusy={isBusy}
          onSendCode={sendOwnershipCode}
          onStart={start}
          onCancel={() => {
            setStep("idle");
            setError(null);
          }}
        />
      ) : null}

      {step === "idle" ? (
        <button
          type="button"
          onClick={() => setStep("form")}
          className="lift mt-3 inline-flex rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold hover:bg-[var(--color-surface)]"
        >
          {t.emailChangeAction}
        </button>
      ) : null}

      <p aria-live="polite" className="mt-2.5 text-[13px] text-[var(--color-danger)] empty:hidden">
        {error}
      </p>
    </div>
  );
}
