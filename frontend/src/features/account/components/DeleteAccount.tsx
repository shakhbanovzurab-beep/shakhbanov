"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { deleteAccount, requestConfirmCode } from "@/features/account/api/client";
import { forgetViewer } from "@/features/auth/hooks/useViewer";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

import { OwnershipCode } from "./OwnershipCode";

const FIELD =
  "w-full rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-[13px] text-[15px] outline-none focus:border-[var(--color-accent)]";

/**
 * Удаление собственного аккаунта.
 *
 * Кнопка не удаляет: она раскрывает подтверждение. Действие необратимо, и
 * одно случайное нажатие в кабинете не должно стирать историю чтения,
 * заметки и избранное.
 *
 * Преград три, и каждая закрывает свою дыру. Собственный адрес, набранный
 * руками, отделяет осознанное действие от случайного нажатия — и заодно от
 * нажатия чужой рукой на несколько секунд оставленном без присмотра ноутбуке.
 * Код на текущий адрес подтверждает, что за клавиатурой владелец:
 * access-токен живёт четверть часа и после кражи открывает кабинет. И список того, что исчезнет, — прямо здесь, перед
 * кнопкой, а не в справке.
 *
 * Читатель, входящий через Яндекс или VK ID, кода не вводит: подтверждает
 * удаление одной своей почтой (решение владельца). Кода он может не получить
 * никогда — почту подтвердил провайдер, а ящиком он не пользуется.
 *
 * Причину отказа показывает сервер: «у аккаунта есть материалы» и «неверный
 * код» — разные вещи, и подменять их общим «не получилось» значит оставить
 * читателя гадать.
 */
export function DeleteAccount({ user, locale }: { user: User; locale: Locale }) {
  const router = useRouter();
  const t = getDictionary(locale);
  const [isOpen, setOpen] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const [secret, setSecret] = useState("");
  const [codeSent, setCodeSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isBusy, setBusy] = useState(false);

  const phraseMatches =
    confirmation.trim().toLowerCase() === user.email.trim().toLowerCase();
  const byService = user.service_login;
  const secretReady = byService || secret.trim().length > 0;

  const sendCode = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      await requestConfirmCode("delete_account");
      setCodeSent(true);
    } catch (caught) {
      setError(errorMessage(caught, t.deleteAccountFailed));
    } finally {
      setBusy(false);
    }
  }, [t.deleteAccountFailed]);

  const submit = useCallback(
    async (event: React.FormEvent) => {
      event.preventDefault();
      if (!phraseMatches || !secretReady) return;
      setBusy(true);
      setError(null);
      try {
        await deleteAccount(
          byService
            ? { confirmation: confirmation.trim() }
            : { confirmation: confirmation.trim(), code: secret.trim() },
        );
        // Cookie гасит сам сервер, поэтому обновление вернёт уже гостя.
        forgetViewer();
        router.replace(localizedPath("/", locale));
        router.refresh();
      } catch (caught) {
        setError(errorMessage(caught, t.deleteAccountFailed));
      } finally {
        setBusy(false);
      }
    },
    [byService, confirmation, locale, phraseMatches, router, secret, secretReady, t.deleteAccountFailed],
  );

  return (
    <section className="mt-[30px] border-t border-[var(--color-divider)] pt-7">
      <h3 className="m-0 text-[18px] font-semibold">{t.deleteAccount}</h3>
      <p className="mt-1.5 mb-4 max-w-[62ch] text-[14px] leading-[1.6] opacity-70">
        {t.deleteAccountLead}
      </p>

      {isOpen ? (
        <form onSubmit={submit} className="max-w-[420px]">
          <ul className="m-0 mb-4 list-disc pl-5 text-[13.5px] leading-[1.7] opacity-75">
            <li>{t.deleteBulletErased}</li>
            <li>{t.deleteBulletComments}</li>
            <li>{t.deleteBulletSessions}</li>
            <li>{t.deleteBulletMail}</li>
          </ul>

          <label className="block">
            <span className="mb-1.5 block text-[13px] opacity-74">
              {t.deleteConfirmPhrase} <b>{user.email}</b>
            </span>
            <input
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
              type="email"
              autoComplete="off"
              spellCheck={false}
              aria-label={t.deleteConfirmPhrase}
              className={FIELD}
            />
          </label>

          {byService ? (
            <p className="mt-3 mb-0 text-[13px] leading-[1.5] opacity-74">
              {t.deleteAccountServiceHint}
            </p>
          ) : (
            <div className="mt-3">
              <OwnershipCode
                locale={locale}
                hint={t.deleteAccountCodeHint}
                codeSent={codeSent}
                code={secret}
                onCode={setSecret}
                onSend={sendCode}
                isBusy={isBusy}
              />
            </div>
          )}

          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={isBusy || !phraseMatches || !secretReady}
              aria-busy={isBusy}
              className="lift inline-flex rounded-full bg-[var(--color-danger)] px-6 py-[13px] text-[15px] font-bold text-[var(--color-on-danger)] disabled:opacity-60"
            >
              {t.deleteAccountConfirm}
            </button>
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                setConfirmation("");
                setSecret("");
                setError(null);
              }}
              className="lift inline-flex rounded-full border border-[var(--color-divider)] px-5 py-[13px] text-[15px] font-bold hover:bg-[var(--color-bg)]"
            >
              {t.deleteAccountCancel}
            </button>
          </div>
        </form>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="lift inline-flex rounded-full border border-[var(--color-divider)] px-5 py-[11px] text-[14px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-bg)]"
        >
          {t.deleteAccountStart}
        </button>
      )}

      <p aria-live="assertive" className="mt-3 text-[14px] text-[var(--color-danger)] empty:hidden">
        {error}
      </p>
    </section>
  );
}
