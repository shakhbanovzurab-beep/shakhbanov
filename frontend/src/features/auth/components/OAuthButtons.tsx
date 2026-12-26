"use client";

import { useState, useTransition } from "react";

import {
  oauthCode,
  oauthToken,
  type OAuthResult,
} from "@/features/auth/api/client";
import { RedirectButton } from "@/features/auth/components/RedirectButton";
import { VkOneTap } from "@/features/auth/components/VkOneTap";
import { YandexButton } from "@/features/auth/components/YandexButton";
import { useButtonVariant } from "@/features/auth/lib/button-variant";
import { oauthErrorMessage, providerName } from "@/features/auth/lib/oauth";
import { ApiError, errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { OAuthProvider } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

type OAuthButtonsProps = {
  providers: OAuthProvider[];
  locale: Locale;
  /** Куда вернуть читателя после входа — туда же, куда и после кода из письма. */
  next: string;
  /** Код отказа, с которым сервис вернул читателя (`/auth?error=…`). */
  error: string | null;
  /** Сервер ответил исходом: сессия, согласия или код из письма. */
  onOutcome: (result: OAuthResult) => void;
  /** У аккаунта второй фактор: challenge уже в cookie. */
  onSecondFactor: () => void;
};

/**
 * Быстрый вход под кнопкой «Продолжить с почтой»: фирменные кнопки Яндекс ID
 * и VK ID, остальные провайдеры — обычной кнопкой с переходом. На телефоне —
 * квадратными знаками в одну строку: слева Яндекс, справа VK. Яндекс просит
 * подписывать блок кнопок-иконок «Войти с помощью» — подпись у разделителя
 * меняется вместе с видом.
 *
 * Сервер отдаёт только настроенных провайдеров; пока их нет, блока нет
 * вовсе — даже разделителя «или». Кнопка, чей SDK не загрузился, сменяется
 * запасной кнопкой с переходом, а не исчезает.
 */
export function OAuthButtons({
  providers,
  locale,
  next,
  error: returned,
  onOutcome,
  onSecondFactor,
}: OAuthButtonsProps) {
  const t = getDictionary(locale);
  const [error, setError] = useState<string | null>(() =>
    returned === null ? null : oauthErrorMessage(returned, t),
  );
  const [fallback, setFallback] = useState<ReadonlySet<string>>(
    () => new Set(),
  );
  // Неудачный вход израсходовал поход: виджеты встают заново с новым.
  const [round, setRound] = useState(0);
  const [isPending, startTransition] = useTransition();
  const variant = useButtonVariant();

  if (providers.length === 0) return null;

  const settle = (request: () => Promise<OAuthResult>) => {
    setError(null);
    startTransition(async () => {
      try {
        onOutcome(await request());
      } catch (caught) {
        if (caught instanceof ApiError && caught.code === "mfa_required") {
          onSecondFactor();
          return;
        }
        const known =
          caught instanceof ApiError && caught.code.startsWith("oauth_");
        setError(
          known
            ? oauthErrorMessage(caught.code, t)
            : errorMessage(caught, t.oauthFailed),
        );
        setRound((value) => value + 1);
      }
    });
  };
  const unavailable = (key: string) =>
    setFallback((keys) => new Set(keys).add(key));

  return (
    <div className="mt-3 flex flex-col gap-2" aria-busy={isPending}>
      <p className="m-0 mb-0.5 flex items-center gap-3 text-[12px] opacity-60">
        <span aria-hidden className="h-px flex-1 bg-[var(--color-divider)]" />
        {variant === "icon" ? t.oauthIconsLead : t.authOr}
        <span aria-hidden className="h-px flex-1 bg-[var(--color-divider)]" />
      </p>
      {variant === null ? (
        // Ширина ещё неизвестна (гидратация): место держится, кнопки ждут.
        <div aria-hidden className="min-h-11" />
      ) : (
        <div
          className={
            variant === "icon"
              ? "flex justify-center gap-3"
              : "flex flex-col gap-2"
          }
        >
          {providers.map((provider) => {
            const id = `${provider.key}-${round}-${variant}`;
            if (provider.key === "yandex" && !fallback.has("yandex")) {
              return (
                <YandexButton
                  key={id}
                  clientId={provider.client_id}
                  locale={locale}
                  variant={variant}
                  onToken={(token) => settle(() => oauthToken("yandex", token))}
                  onUnavailable={() => unavailable("yandex")}
                />
              );
            }
            if (provider.key === "vk" && !fallback.has("vk")) {
              return (
                <VkOneTap
                  key={id}
                  clientId={provider.client_id}
                  locale={locale}
                  next={next}
                  variant={variant}
                  onCode={(grant) => settle(() => oauthCode("vk", grant))}
                  onUnavailable={() => unavailable("vk")}
                />
              );
            }
            return (
              <RedirectButton
                key={id}
                provider={provider.key}
                label={`${t.oauthSignIn} ${providerName(provider.key, provider.title, t)}`}
                next={next}
                variant={variant}
                onError={setError}
                fallbackMessage={t.oauthFailed}
              />
            );
          })}
        </div>
      )}
      {isPending ? (
        <p role="status" className="m-0 text-center text-[13px] opacity-70">
          {t.oauthWorking}
        </p>
      ) : null}
      {error === null ? null : (
        <p role="alert" className="m-0 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
      )}
    </div>
  );
}
