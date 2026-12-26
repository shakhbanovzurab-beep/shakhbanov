import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { fetchPosts } from "@/features/posts/api/queries";
import { PostMosaic } from "@/features/posts/components/PostMosaic";
import { fetchTag, fetchTags } from "@/features/taxonomy/api/queries";
import type { Locale, TagRead } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { breadcrumbsJsonLd, collectionJsonLd } from "@/shared/lib/json-ld";
import { JsonLd } from "@/shared/ui/JsonLd";
import { resolveLocale } from "@/shared/lib/locale";
import { isCanonicalSlug } from "@/shared/lib/slug";
import { localizedPath } from "@/shared/lib/locale-path";
import { parsePage } from "@/shared/lib/pagination";
import { absoluteUrl, alternates, ogImage, pageUrl, paginationLinks } from "@/shared/lib/seo";
import { Pagination } from "@/shared/ui/Pagination";
import { postPath } from "@/shared/lib/post-path";

export const revalidate = 300;

const PAGE_SIZE = 12;
/** Сколько соседних тегов показать внизу — перелинковка между срезами. */
const NEIGHBOURS = 16;
/**
 * Порог индексации тега.
 *
 * Тег с одним-двумя материалами не отвечает ни на один запрос: он повторяет
 * содержимое самих материалов и конкурирует с ними же. Старый сайт
 * показывает, куда это приводит: 32 проиндексированных тега на 79 материалов.
 *
 * Значение обязано совпадать с `TAG_INDEX_THRESHOLD` бэкенда: тот по этому же
 * порогу решает, попадёт ли тег в карту сайта. Разъехавшись, они дали бы
 * адрес, который карта предлагает краулеру, а страница встречает `noindex`.
 */
const INDEX_THRESHOLD = Number(process.env.TAG_INDEX_THRESHOLD ?? 3) || 3;

/** Индексируется ли страница тега при таком числе материалов. */
function indexable(postCount: number): boolean {
  return postCount >= INDEX_THRESHOLD;
}

type PageProps = {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ page?: string }>;
};

/** Описание страницы тега: имя тега в естественной фразе, а не список слов. */
function describe(tag: TagRead, locale: Locale): string {
  return locale === "en"
    ? `Posts tagged “${tag.name}”: ${tag.post_count} in total.`
    : `Материалы с тегом «${tag.name}» — всего ${tag.post_count}.`;
}

export async function generateMetadata({ params, searchParams }: PageProps): Promise<Metadata> {
  const [{ slug }, query, locale] = await Promise.all([params, searchParams, resolveLocale()]);
  const t = getDictionary(locale);
  const missing = { title: t.notFound, robots: { index: false } };
  const tag = isCanonicalSlug(slug) ? await fetchTag(slug) : null;
  if (!tag) return missing;

  const page = parsePage(query.page);
  const title = page === 1 ? tag.name : `${tag.name} — ${t.pageWord} ${page}`;

  return {
    title,
    description: describe(tag, locale),
    alternates: alternates(pageUrl(`/tag/${tag.slug}`, page), locale),
    // Тонкий тег не висит в индексе, но ссылки с него работают: follow
    // оставляет вес течь на материалы, а сама страница выпадает из выдачи.
    robots: indexable(tag.post_count) ? undefined : { index: false, follow: true },
    openGraph: { type: "website", title, description: describe(tag, locale), images: [ogImage(locale)] },
  };
}

export default async function TagPage({ params, searchParams }: PageProps) {
  const [{ slug }, query, locale] = await Promise.all([params, searchParams, resolveLocale()]);
  // Слаг неканоничной формы тегом быть не может: API ответил бы на него 422.
  if (!isCanonicalSlug(slug)) notFound();
  const tag = await fetchTag(slug);
  if (!tag) notFound();

  const page = parsePage(query.page);
  const t = getDictionary(locale);
  const basePath = `/tag/${tag.slug}`;

  const [posts, siblings] = await Promise.all([
    fetchPosts({ tag: tag.slug, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE }),
    fetchTags(NEIGHBOURS),
  ]);
  const totalPages = Math.max(1, Math.ceil(posts.total / PAGE_SIZE));
  // За последней страницей списка материалов нет: пустой 200 по
  // бесконечному ряду адресов — ловушка обхода и тонкий контент.
  if (page > totalPages) notFound();

  const jsonLd = [
    breadcrumbsJsonLd([
      { name: t.home, url: absoluteUrl("/", locale) },
      { name: t.articles, url: absoluteUrl("/blog", locale) },
      { name: tag.name, url: absoluteUrl(basePath, locale) },
    ]),
    collectionJsonLd({
      name: tag.name,
      description: describe(tag, locale),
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
          {tag.name}
        </span>
      </nav>

      <p className="mb-3 text-[12px] font-bold tracking-[0.2em] uppercase opacity-64">
        {t.tagKicker}
      </p>
      <h1 className="m-0 mb-3 text-[clamp(40px,5vw,76px)] tracking-[-0.035em] @max-[900px]/app:text-[clamp(36px,12cqw,64px)]">
        {tag.name}
      </h1>
      <p className="mb-[38px] text-[17px] opacity-70">
        {posts.total} {t.materials}
      </p>

      {posts.items.length > 0 ? (
        <PostMosaic posts={posts.items} locale={locale} fallbackKicker={t.lab} />
      ) : (
        <div className="rounded-[32px] border border-dashed border-[var(--color-divider)] px-5 py-[70px] text-center">
          <p className="font-[family-name:var(--font-heading)] text-[24px] tracking-[-0.02em]">
            {t.nothingTitle}
          </p>
          <p className="mt-2.5 opacity-70">{t.nothingLead}</p>
        </div>
      )}

      <Pagination
        basePath={basePath}
        query=""
        page={page}
        totalPages={totalPages}
        locale={locale}
        labels={{ nav: t.pagination, previous: t.previousPage, next: t.nextPage, page: t.pageWord }}
      />

      <SiblingTags tags={siblings} current={tag.slug} locale={locale} title={t.tagsTitle} />
    </main>
  );
}

/** Соседние теги: без них страница тега — тупик без единой исходящей ссылки. */
function SiblingTags({
  tags,
  current,
  locale,
  title,
}: {
  tags: TagRead[];
  current: string;
  locale: Locale;
  title: string;
}) {
  const others = tags.filter((tag) => tag.slug !== current);
  if (others.length === 0) return null;

  return (
    <section className="mt-16 border-t border-[var(--color-divider)] pt-8">
      <h2 className="m-0 mb-4 text-[20px] tracking-[-0.02em]">{title}</h2>
      <div className="flex flex-wrap gap-2">
        {others.map((tag) => (
          <Link
            key={tag.id}
            href={localizedPath(`/tag/${tag.slug}`, locale)}
            className="lift rounded-full border border-[var(--color-divider)] px-[15px] py-2 text-[13px] font-semibold hover:border-[var(--color-accent)]"
          >
            {tag.name}
            <span className="ml-2 font-mono text-[12px] opacity-55">{tag.post_count}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
