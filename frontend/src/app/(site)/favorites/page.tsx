import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { SavedTab } from "@/features/account/components/SavedTab";
import { fetchCurrentUser } from "@/features/auth/api/queries";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";
import { loginPath } from "@/shared/lib/locale-path";

export async function generateMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.saved, robots: { index: false, follow: false } };
}
export const dynamic = "force-dynamic";

/**
 * Отдельная страница избранного.
 *
 * Список рисует тот же компонент, что и вкладка кабинета: две копии одного
 * списка разъезжаются на первой же правке — в одной появляется массовое
 * снятие, в другой нет, и читатель, пришедший по ссылке с главной, получает
 * урезанную версию того, что видел в кабинете вчера.
 */
export default async function FavoritesPage() {
  const [locale, user] = await Promise.all([
    resolveLocale(),
    fetchCurrentUser(),
  ]);
  if (!user) redirect(loginPath("/favorites", locale));

  const t = getDictionary(locale);

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <h1 className="m-0 mb-9 text-[52px] tracking-[-0.035em] @max-[900px]/app:text-[clamp(28px,8cqw,40px)]">
        {t.saved}
      </h1>
      <SavedTab locale={locale} showHeading={false} />
    </main>
  );
}
