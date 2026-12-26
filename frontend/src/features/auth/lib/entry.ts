import "server-only";

import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { fetchCurrentUser, fetchSignInProviders } from "@/features/auth/api/queries";
import type { AuthFlowProps, AuthStart } from "@/features/auth/components/AuthFlow";
import { PROVIDER_KEY } from "@/features/auth/lib/oauth";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { captchaSiteKey } from "@/shared/lib/captcha";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";
import { DEFAULT_NEXT, safeNext } from "@/shared/lib/safe-next";

export type AuthSearchParams = Promise<{
  next?: string;
  step?: string;
  error?: string;
  provider?: string;
}>;

/**
 * Окно входа служебное: в индекс оно не идёт ни прямой ссылкой, ни поверх
 * другой страницы. Заголовок — на языке версии сайта.
 */
export async function authMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.login, robots: { index: false, follow: false } };
}

/**
 * Всё, что нужно окну входа с сервера, — одинаково для прямой ссылки и для
 * окна поверх страницы.
 *
 * Вошедшего читателя окно не показывает. Адрес возврата — только внутренний
 * путь (открытый редирект недопустим) и на языке формы: вход на английской
 * версии не уводит на русскую.
 */
export async function loadAuth(
  searchParams: AuthSearchParams,
): Promise<{ locale: Locale; next: string; flow: AuthFlowProps }> {
  const [params, locale, user, providers] = await Promise.all([
    searchParams,
    resolveLocale(),
    fetchCurrentUser(),
    fetchSignInProviders(),
  ]);
  if (user) redirect(localizedPath(DEFAULT_NEXT, locale));

  const next = localizedPath(safeNext(params.next), locale);
  return {
    locale,
    next,
    flow: {
      next,
      locale,
      captchaSiteKey: captchaSiteKey(),
      start: startOf(params),
      providers,
      oauthError: typeof params.error === "string" ? params.error : null,
    },
  };
}

/** Шаг, с которого открывается форма, по адресу, на который привёл сервер. */
function startOf(params: Awaited<AuthSearchParams>): AuthStart {
  if (params.step === "mfa") return { kind: "mfa" };
  const provider = params.provider && PROVIDER_KEY.test(params.provider) ? params.provider : null;
  if (provider !== null && (params.step === "link" || params.step === "consent")) {
    return { kind: params.step, provider };
  }
  return { kind: "email" };
}
