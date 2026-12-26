import type { Metadata } from "next";

import { fetchRecommendations } from "@/features/recsys/api/queries";
import { SearchBox } from "@/features/search/components/SearchBox";
import { fetchCategories } from "@/features/taxonomy/api/queries";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";

/** Страница поиска не должна попадать в индекс: у неё нет собственного контента. */
export async function generateMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.search, robots: { index: false, follow: true } };
}

type SearchParams = Promise<{ q?: string }>;

export default async function SearchPage({ searchParams }: { searchParams: SearchParams }) {
  const [params, locale] = await Promise.all([searchParams, resolveLocale()]);
  const t = getDictionary(locale);

  const [categories, recommendations] = await Promise.all([
    fetchCategories(),
    fetchRecommendations("search_idle", { limit: 4 }),
  ]);

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <h1 className="sr-only">{t.searchAll}</h1>
      <SearchBox
        locale={locale}
        categories={categories}
        recommendations={recommendations?.items.map((item) => item.post) ?? []}
        initialQuery={params.q ?? ""}
        labels={{
          placeholder: t.paletteHint,
          sections: t.sections,
          recsTitle: t.recsTitle,
          emptyTitle: t.nothingTitle,
          emptyLead: t.nothingLead,
          found: t.found,
          of: t.of,
        }}
      />
    </main>
  );
}
