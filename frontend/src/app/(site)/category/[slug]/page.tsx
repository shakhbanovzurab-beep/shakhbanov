import type { Metadata } from "next";
import Link from "next/link";
import { notFound, permanentRedirect } from "next/navigation";

import { fetchPosts } from "@/features/posts/api/queries";
import { PostMosaic } from "@/features/posts/components/PostMosaic";
import { fetchCategories } from "@/features/taxonomy/api/queries";
import type { CategoryRead, Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { breadcrumbsJsonLd, collectionJsonLd } from "@/shared/lib/json-ld";
import { JsonLd } from "@/shared/ui/JsonLd";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";
import { parsePage } from "@/shared/lib/pagination";
import { absoluteUrl, alternates, ogImage, pageUrl, paginationLinks } from "@/shared/lib/seo";
import { Pagination } from "@/shared/ui/Pagination";
import { NEWS_CATEGORY, postPath } from "@/shared/lib/post-path";


export const revalidate = 300;

const PAGE_SIZE = 12;

type PageProps = {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ page?: string }>;
};

/** Описание раздела: своё, если редакция его написала, иначе — осмысленный запас. */
function describe(category: CategoryRead, locale: Locale): string {
  if (category.description) return category.description;
  return locale === "en"
    ? `Posts in the “${category.name}” section: ${category.post_count} in total.`
    : `Материалы раздела «${category.name}» — всего ${category.post_count}.`;
}

export async function generateMetadata({ params, searchParams }: PageProps): Promise<Metadata> {
  const [{ slug }, query, locale, categories] = await Promise.all([
    params,
    searchParams,
    resolveLocale(),
    fetchCategories(),
  ]);
  const category = categories.find((item) => item.slug === slug);
  const t = getDictionary(locale);
  if (!category) return { title: t.notFound, robots: { index: false } };

  const page = parsePage(query.page);
  const title = page === 1 ? category.name : `${category.name} — ${t.pageWord} ${page}`;
  const description = describe(category, locale);

  return {
    title,
    description,
    alternates: alternates(
      pageUrl(`/category/${category.slug}`, page),
      locale,
      undefined,
      `/rss.xml?category=${category.slug}`,
    ),
    robots: category.post_count > 0 ? undefined : { index: false, follow: true },
    openGraph: { type: "website", title, description, images: [ogImage(locale)] },
  };
}

export default async function CategoryPage({ params, searchParams }: PageProps) {
  const [{ slug }, query, locale, categories] = await Promise.all([
    params,
    searchParams,
    resolveLocale(),
    fetchCategories(),
  ]);
  // Рубрика новостей — это архив `/news` (D-09, N-01): второй адрес того же
  // списка был бы дублем, поэтому сюда — один 301 туда.
  if (slug === NEWS_CATEGORY) permanentRedirect(localizedPath("/news", locale));
  const category = categories.find((item) => item.slug === slug);
  if (!category) notFound();

  const page = parsePage(query.page);
  const t = getDictionary(locale);
  const basePath = `/category/${category.slug}`;
  const description = describe(category, locale);

  const posts = await fetchPosts({
    category: slug,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });
  const totalPages = Math.max(1, Math.ceil(posts.total / PAGE_SIZE));
  // За последней страницей списка материалов нет: пустой 200 по
  // бесконечному ряду адресов — ловушка обхода и тонкий контент.
  if (page > totalPages) notFound();

  const jsonLd = [
    breadcrumbsJsonLd([
      { name: t.home, url: absoluteUrl("/", locale) },
      { name: t.articles, url: absoluteUrl("/blog", locale) },
      { name: category.name, url: absoluteUrl(basePath, locale) },
    ]),
    collectionJsonLd({
      name: category.name,
      description,
      url: absoluteUrl(pageUrl(basePath, page), locale),
      items: posts.items.map((post) => ({
        title: post.title,
        url: absoluteUrl(postPath(post), locale),
      })),
    }),
  ];

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />
      {paginationLinks(basePath, page, totalPages, locale).map((link) => (
        <link key={link.rel} rel={link.rel} href={link.href} />
      ))}


      <nav
        aria-label={t.breadcrumbs}
        className="mb-6 flex flex-wrap items-center gap-3 text-[12px] tracking-[0.16em] uppercase opacity-70"
      >
        <Link href={localizedPath("/", locale)}>{t.home}</Link>
        <span aria-hidden>/</span>
        <Link href={localizedPath("/blog", locale)}>{t.articles}</Link>
        <span aria-hidden>/</span>
        <span aria-current="page" className="text-[var(--color-accent)]">
          {category.name}
        </span>
      </nav>

      <h1 className="m-0 mb-4 text-[clamp(40px,5vw,76px)] tracking-[-0.035em] @max-[900px]/app:text-[clamp(36px,12cqw,64px)]">
        {category.name}
      </h1>
      <p className="mb-4 max-w-[62ch] text-[17px] leading-[1.6] opacity-74">{description}</p>
      {/* Та же ссылка, что объявлена в метаданных, — но видимая: автопоиск
          подписки понимает читалка, а человек ищет ссылку глазами. */}
      <a
        href={`/rss.xml?category=${category.slug}&locale=${locale}`}
        className="mb-[38px] inline-flex text-[14px] font-bold text-[var(--color-accent-700)]"
      >
        RSS {category.name}
      </a>

      <PostMosaic posts={posts.items} locale={locale} fallbackKicker={category.name} />

      <Pagination
        basePath={basePath}
        query=""
        page={page}
        totalPages={totalPages}
        locale={locale}
        labels={{ nav: t.pagination, previous: t.previousPage, next: t.nextPage, page: t.pageWord }}
      />

      <SectionIndex categories={categories} current={category.slug} locale={locale} title={t.indexTitle} />
    </main>
  );
}

/** Соседние разделы: без них страница раздела не ведёт никуда, кроме статей. */
function SectionIndex({
  categories,
  current,
  locale,
  title,
}: {
  categories: CategoryRead[];
  current: string;
  locale: Locale;
  title: string;
}) {
  const others = categories.filter((item) => item.slug !== current);
  if (others.length === 0) return null;

  return (
    <section className="mt-16 border-t border-[var(--color-divider)] pt-8">
      <h2 className="m-0 mb-4 text-[20px] tracking-[-0.02em]">{title}</h2>
      <div className="flex flex-wrap gap-2">
        {others.map((item) => (
          <Link
            key={item.id}
            href={localizedPath(`/category/${item.slug}`, locale)}
            className="lift rounded-full border border-[var(--color-divider)] px-[15px] py-2 text-[13px] font-semibold hover:border-[var(--color-accent)]"
          >
            {item.name}
            <span className="ml-2 font-mono text-[12px] opacity-55">{item.post_count}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
