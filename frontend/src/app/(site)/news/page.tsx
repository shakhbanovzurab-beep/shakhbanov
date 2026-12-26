import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { fetchPosts } from "@/features/posts/api/queries";
import { PostRows } from "@/features/posts/components/PostRows";
import { getDictionary, type Dictionary } from "@/shared/i18n/dictionary";
import { breadcrumbsJsonLd, collectionJsonLd } from "@/shared/lib/json-ld";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";
import { parsePage } from "@/shared/lib/pagination";
import { absoluteUrl, alternates, ogImage, pageUrl, paginationLinks } from "@/shared/lib/seo";
import { JsonLd } from "@/shared/ui/JsonLd";
import { Pagination } from "@/shared/ui/Pagination";
import { NEWS_CATEGORY, postPath } from "@/shared/lib/post-path";

/*
 * Архив новостей `/news` (D-09, N-01): отдельный раздел, чтобы заметки машины
 * и короткие новости не размывали ленту статей и хабы кластеров. Архив без
 * единой новости на языке страницы отвечает 404 — пустая индексируемая
 * страница была бы тонким контентом, и в карте сайта её тоже нет.
 */

export const revalidate = 60;

const PAGE_SIZE = 20;
const BASE_PATH = "/news";
/** Фид раздела: у новостей он свой (D-09, R-02). */
const FEED = `/rss.xml?category=${NEWS_CATEGORY}`;

type SearchParams = Promise<{ page?: string }>;

/** Со второй страницы номер входит в заголовок — иначе страницы архива дублируют друг друга (AR-13). */
function listTitle(t: Dictionary, page: number): string {
  return page === 1 ? t.news : `${t.news} — ${t.pageWord} ${page}`;
}

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const [params, locale] = await Promise.all([searchParams, resolveLocale()]);
  const t = getDictionary(locale);
  const page = parsePage(params.page);
  return {
    title: listTitle(t, page),
    description: t.newsLead,
    // Языковая пара не объявляется: английский архив существует, только
    // пока есть английские новости, и hreflang не вправе звать на 404 (T-61).
    alternates: alternates(pageUrl(BASE_PATH, page), locale, [locale], FEED),
    openGraph: { type: "website", title: t.news, description: t.newsLead, images: [ogImage(locale)] },
  };
}

export default async function NewsArchivePage({ searchParams }: { searchParams: SearchParams }) {
  const [params, locale] = await Promise.all([searchParams, resolveLocale()]);
  const t = getDictionary(locale);
  const page = parsePage(params.page);

  const news = await fetchPosts({
    category: NEWS_CATEGORY,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });
  const totalPages = Math.max(1, Math.ceil(news.total / PAGE_SIZE));
  // Нет новостей — нет и архива; страница за последней — тоже 404 (T-14).
  if (news.total === 0 || page > totalPages) notFound();

  const jsonLd = [
    breadcrumbsJsonLd([
      { name: t.home, url: absoluteUrl("/", locale) },
      { name: t.news, url: absoluteUrl(BASE_PATH, locale) },
    ]),
    collectionJsonLd({
      name: t.news,
      description: t.newsLead,
      url: absoluteUrl(pageUrl(BASE_PATH, page), locale),
      items: news.items.map((item) => ({ title: item.title, url: absoluteUrl(postPath(item), locale) })),
    }),
  ];

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />
      {paginationLinks(BASE_PATH, page, totalPages, locale).map((link) => (
        <link key={link.rel} rel={link.rel} href={link.href} />
      ))}

      <nav
        aria-label={t.breadcrumbs}
        className="mb-6 flex flex-wrap items-center gap-3 text-[12px] tracking-[0.16em] uppercase opacity-70"
      >
        <Link href={localizedPath("/", locale)}>{t.home}</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">{t.news}</span>
      </nav>

      <h1 className="m-0 mb-2 text-[clamp(44px,5.4vw,84px)] tracking-[-0.035em] @max-[900px]/app:text-[clamp(40px,13cqw,72px)]">
        {t.news}
      </h1>
      <p className="mb-[34px] max-w-[62ch] text-[17px] opacity-70">{t.newsLead}</p>

      <PostRows posts={news.items} locale={locale} />

      <Pagination
        basePath={BASE_PATH}
        query=""
        page={page}
        totalPages={totalPages}
        locale={locale}
        labels={{ nav: t.pagination, previous: t.previousPage, next: t.nextPage, page: t.pageWord }}
      />
    </main>
  );
}
