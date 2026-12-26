import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { fetchPosts } from "@/features/posts/api/queries";
import { CategoryFilters, SortBar } from "@/features/posts/components/BlogFilters";
import { EmptyState } from "@/features/posts/components/EmptyFeed";
import { PostRows } from "@/features/posts/components/PostRows";
import {
  filterQuery,
  parseFilters,
  type Filters,
  type SearchParams,
} from "@/features/posts/lib/blog-filters";
import { fetchCategories, fetchTags } from "@/features/taxonomy/api/queries";
import { TagCloud } from "@/features/taxonomy/components/TagCloud";
import { getDictionary, type Dictionary } from "@/shared/i18n/dictionary";
import { breadcrumbsJsonLd, collectionJsonLd } from "@/shared/lib/json-ld";
import { JsonLd } from "@/shared/ui/JsonLd";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";
import { absoluteUrl, alternates, ogImage, pageUrl, paginationLinks } from "@/shared/lib/seo";
import { Pagination } from "@/shared/ui/Pagination";
import { NEWS_CATEGORY, postPath } from "@/shared/lib/post-path";

export const revalidate = 60;

const PAGE_SIZE = 12;
const BASE_PATH = "/blog";
/** Сколько тегов показывать в облаке под фильтрами разделов. */
const TAG_CLOUD = 24;

/**
 * Заголовок страницы списка.
 *
 * Со второй страницы номер входит в заголовок: без него у всех страниц ленты
 * один и тот же title, и в выдаче они выглядят дублями друг друга.
 */
function listTitle(t: Dictionary, page: number): string {
  return page === 1 ? t.allArticles : `${t.allArticles} — ${t.pageWord} ${page}`;
}

export async function generateMetadata({
  searchParams,
}: {
  searchParams: SearchParams;
}): Promise<Metadata> {
  const [params, locale] = await Promise.all([searchParams, resolveLocale()]);
  const t = getDictionary(locale);
  const filters = parseFilters(params);
  const query = filterQuery(filters);

  // Отфильтрованная лента — тот же набор материалов под другим срезом.
  // Индексировать её незачем: раздел и тег уже имеют собственные страницы,
  // где то же содержимое лежит по человекопонятному адресу.
  const isFiltered = Boolean(filters.category || filters.tag);

  return {
    title: listTitle(t, filters.page),
    description: t.seriesLead,
    alternates: alternates(pageUrl(BASE_PATH, filters.page, query), locale),
    robots: isFiltered ? { index: false, follow: true } : undefined,
    openGraph: { type: "website", title: t.allArticles, description: t.seriesLead, images: [ogImage(locale)] },
  };
}

export default async function BlogPage({ searchParams }: { searchParams: SearchParams }) {
  const [params, locale] = await Promise.all([searchParams, resolveLocale()]);
  const t = getDictionary(locale);
  const filters = parseFilters(params);

  const [posts, categories, tags] = await Promise.all([
    // Новости в ленте статей не живут: у них свой архив `/news` (D-09, N-01).
    fetchPosts({
      category: filters.category,
      exclude_category: NEWS_CATEGORY,
      tag: filters.tag,
      sort: filters.sort,
      limit: PAGE_SIZE,
      offset: (filters.page - 1) * PAGE_SIZE,
    }),
    fetchCategories(),
    fetchTags(TAG_CLOUD),
  ]);

  // Рубрика новостей — архив `/news`, а не раздел ленты статей.
  const sections = categories.filter((category) => category.slug !== NEWS_CATEGORY);
  const query = filterQuery(filters);
  const totalPages = Math.max(1, Math.ceil(posts.total / PAGE_SIZE));
  // Страница за последней — пустой список по адресу, который отвечает 200 и
  // канонизирует сам себя. Таких адресов бесконечно много, каждый из них
  // тонкий, и все они тратят обход, который должен доставаться материалам.
  if (filters.page > totalPages) notFound();
  const path = (patch: Partial<Filters>) =>
    localizedPath(pageUrl(BASE_PATH, 1, filterQuery(filters, patch)), locale);

  const jsonLd = [
    breadcrumbsJsonLd([
      { name: t.home, url: absoluteUrl("/", locale) },
      { name: t.articles, url: absoluteUrl(BASE_PATH, locale) },
    ]),
    collectionJsonLd({
      name: t.allArticles,
      description: t.seriesLead,
      url: absoluteUrl(pageUrl(BASE_PATH, filters.page, query), locale),
      items: posts.items.map((post) => ({
        title: post.title,
        url: absoluteUrl(postPath(post), locale),
      })),
    }),
  ];

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />
      {/* rel=prev/next: Google их больше не учитывает, Яндекс — учитывает,
          а React сам поднимает <link> в <head>. */}
      {paginationLinks(BASE_PATH, filters.page, totalPages, locale).map((link) => (
        <link key={link.rel} rel={link.rel} href={link.href} />
      ))}

      <nav
        aria-label={t.breadcrumbs}
        className="mb-6 flex flex-wrap items-center gap-3 text-[12px] tracking-[0.16em] uppercase opacity-70"
      >
        <Link href={localizedPath("/", locale)}>{t.home}</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">{t.articles}</span>
      </nav>

      <h1 className="m-0 mb-2 text-[clamp(44px,5.4vw,84px)] tracking-[-0.035em] @max-[900px]/app:text-[clamp(40px,13cqw,72px)]">
        {t.allArticles}
      </h1>
      <p className="mb-[34px] text-[17px] opacity-70">
        {posts.total} {t.materials} · {sections.length} {t.sections}
      </p>

      <CategoryFilters
        categories={sections}
        active={filters.category}
        path={path}
        label={t.allArticles}
        locale={locale}
      />

      <SortBar filters={filters} path={path} totalPages={totalPages} locale={locale} />

      {posts.items.length > 0 ? (
        <PostRows posts={posts.items} locale={locale} />
      ) : (
        <EmptyState title={t.nothingTitle} lead={t.nothingLead} />
      )}

      <Pagination
        basePath={BASE_PATH}
        query={query}
        page={filters.page}
        totalPages={totalPages}
        locale={locale}
        labels={{
          nav: t.pagination,
          previous: t.previousPage,
          next: t.nextPage,
          page: t.pageWord,
        }}
      />

      <TagCloud tags={tags} locale={locale} title={t.tagsTitle} />
    </main>
  );
}
