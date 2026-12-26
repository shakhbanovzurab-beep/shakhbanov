import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AccountShell } from "@/features/account/components/AccountShell";
import { isTab, type TabKey } from "@/features/account/lib/tabs";
import { fetchCurrentUser } from "@/features/auth/api/queries";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";
import { loginPath } from "@/shared/lib/locale-path";

/** Кабинет персонален: индексировать и кэшировать его нельзя. */
export async function generateMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.account, robots: { index: false, follow: false } };
}
export const dynamic = "force-dynamic";

type SearchParams = Promise<{ tab?: string }>;

/**
 * Кабинет.
 *
 * Сервер делает ровно две вещи: проверяет, что читатель вошёл, и отдаёт его
 * профиль первым кадром — чтобы имя и аватар были на экране сразу, без
 * мигания загрузки. Всё остальное — разделы, их данные и их состояния —
 * живёт в браузере: переключение вкладок не должно перезапрашивать весь
 * кабинет целиком.
 *
 * Разделы, попавшие в адрес (`?tab=`), открываются сразу: ссылку на «мои
 * комментарии» можно сохранить и отправить, а круг читателя в шапке ведёт
 * прямо в уведомления, когда на нём горит счётчик.
 */
export default async function AccountPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  const [params, locale, user] = await Promise.all([
    searchParams,
    resolveLocale(),
    fetchCurrentUser(),
  ]);
  if (!user) redirect(loginPath("/account", locale));

  const initialTab: TabKey = isTab(params.tab) ? params.tab : "profile";

  return <AccountShell user={user} locale={locale} initialTab={initialTab} />;
}
