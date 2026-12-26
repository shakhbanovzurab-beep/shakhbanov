"use client";

import { useCallback, useState } from "react";

import { startOAuth, unlinkOAuth } from "@/features/account/api/client";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { OAuthLink, OAuthProvider } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate } from "@/shared/lib/format";
import { useToast } from "@/shared/ui/Toaster";

/**
 * Подключённые сервисы во вкладке «Безопасность».
 *
 * Список провайдеров приходит с сервера и пуст, пока не заданы настройки:
 * кнопка входа, ведущая в отказ, хуже отсутствующей. Поэтому раздел целиком
 * исчезает, когда подключать нечего, — а не показывает пустую рамку с
 * обещанием «скоро».
 *
 * Отключить последний способ войти нельзя, и решает это сервер: у аккаунта,
 * заведённого через сервис, может не быть ни пароля, ни подтверждённой почты,
 * и отключение единственной привязки заперло бы читателя снаружи.
 */
export function LinkedServices({
  locale,
  providers,
  links,
  onChange,
}: {
  locale: Locale;
  providers: OAuthProvider[];
  links: OAuthLink[];
  onChange: () => void;
}) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [isBusy, setBusy] = useState(false);

  const connect = useCallback(
    async (provider: string) => {
      setBusy(true);
      try {
        // Переход, а не всплывающее окно: всплывающие окна режут браузеры, а
        // возврат провайдера всё равно приходит на нашу страницу.
        window.location.href = (await startOAuth(provider)).url;
      } catch (caught) {
        notify(errorMessage(caught, t.actionFailed), "error");
      } finally {
        setBusy(false);
      }
    },
    [notify, t.actionFailed],
  );

  const disconnect = useCallback(
    async (provider: string) => {
      setBusy(true);
      try {
        await unlinkOAuth(provider);
        notify(t.oauthUnlinked);
        onChange();
      } catch (caught) {
        notify(errorMessage(caught, t.actionFailed), "error");
      } finally {
        setBusy(false);
      }
    },
    [notify, onChange, t.actionFailed, t.oauthUnlinked],
  );

  if (providers.length === 0 && links.length === 0) return null;

  const connected = new Set(links.map((item) => item.provider));

  return (
    <section className="mb-8">
      <h3 className="m-0 mb-1 text-[12px] font-bold tracking-[0.12em] uppercase opacity-55">
        {t.oauthTitle}
      </h3>
      <p className="mt-2 mb-3.5 max-w-[62ch] text-[13.5px] leading-[1.6] opacity-70">
        {t.oauthLead}
      </p>

      <ul className="flex flex-col">
        {links.map((item) => (
          <li
            key={item.provider}
            className="flex flex-wrap items-center gap-3 border-t border-[var(--color-divider)] py-3.5"
          >
            <div className="min-w-0 flex-1">
              <p className="m-0 text-[15px] font-semibold">{item.title}</p>
              <p className="m-0 mt-1 text-[13px] opacity-64">
                {item.email ? `${item.email} · ` : ""}
                {t.oauthLinkedAt} {formatDate(item.linked_at, locale)}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void disconnect(item.provider)}
              disabled={isBusy}
              className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-bg)] disabled:opacity-60"
            >
              {t.oauthUnlink}
            </button>
          </li>
        ))}

        {providers.flatMap((provider) =>
          connected.has(provider.key)
            ? []
            : [
                <li
                  key={provider.key}
                  className="flex flex-wrap items-center gap-3 border-t border-[var(--color-divider)] py-3.5"
                >
                  <span className="min-w-0 flex-1 text-[15px] opacity-70">
                    {provider.title}
                  </span>
                  <button
                    type="button"
                    onClick={() => void connect(provider.key)}
                    disabled={isBusy}
                    className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold hover:bg-[var(--color-bg)] disabled:opacity-60"
                  >
                    {t.oauthLink}
                  </button>
                </li>,
              ],
        )}
      </ul>
    </section>
  );
}
