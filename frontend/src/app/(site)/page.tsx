import type { Metadata } from "next";
import Link from "next/link";

import { ArchiveSection } from "@/features/home/components/ArchiveSection";
import { Hero } from "@/features/home/components/HomeHero";
import { LetterAndAuthor } from "@/features/home/components/LetterAndAuthor";
import { PopularAndIndex } from "@/features/home/components/PopularAndIndex";
import { SectionHead } from "@/features/home/components/SectionHead";
import { SeriesIndex } from "@/features/home/components/SeriesIndex";
import { ShortReads } from "@/features/home/components/ShortReads";
import { Spotlight } from "@/features/home/components/Spotlight";
import { AFTER_MOSAIC, SHORT_READS, SPOTLIGHT } from "@/features/home/lib/home-feed";
import { HOME_META, siteJsonLd } from "@/features/home/lib/home-meta";
import { LatestNews } from "@/features/news/components/LatestNews";
import { fetchPosts } from "@/features/posts/api/queries";
import { PersonalRecommendations } from "@/features/recsys/components/PersonalRecommendations";
import { PostMosaic } from "@/features/posts/components/PostMosaic";
import { fetchCategories, fetchSeries } from "@/features/taxonomy/api/queries";
import { CategoryMarquee } from "@/features/taxonomy/components/CategoryMarquee";
import { getDictionary } from "@/shared/i18n/dictionary";
import { JsonLd } from "@/shared/ui/JsonLd";
import { localizedPath } from "@/shared/lib/locale-path";
import { resolveLocale } from "@/shared/lib/locale";
import { alternates, ogImage } from "@/shared/lib/seo";
import { NEWS_CATEGORY } from "@/shared/lib/post-path";

// Страница одинакова для всех читателей, поэтому её HTML кэшируется и
// пересобирается по расписанию либо по сигналу публикации.
export const revalidate = 300;

/** Сколько новостей показывает блок на главной: строка из четырёх на широком экране. */
const LATEST_NEWS = 4;
/** Подборки статей идут без новостей: у них свой блок и свой архив (D-09). */
const ARTICLES = { exclude_category: NEWS_CATEGORY } as const;

/**
 * Метаданные главной заданы страницей, а не только макетом.
 *
 * Шаблон заголовка из макета приписывает « — shakhbanov.org» ко всему; на
 * главной это дало бы имя сайта дважды, поэтому заголовок абсолютный.
 */
export async function generateMetadata(): Promise<Metadata> {
  const locale = await resolveLocale();
  const meta = HOME_META[locale];

  return {
    title: { absolute: meta.title },
    description: meta.description,
    alternates: alternates("/", locale),
    openGraph: { title: meta.title, description: meta.description, type: "website", images: [ogImage(locale)] },
  };
}

export default async function HomePage() {
  const locale = await resolveLocale();
  const t = getDictionary(locale);

  // Запросы независимы, поэтому идут параллельно: последовательный await
  // сложил бы их задержки и отодвинул первый байт.
  const [feed, news, shortReads, spotlight, archive, popular, series, categories] = await Promise.all([
    fetchPosts({ ...ARTICLES, limit: AFTER_MOSAIC }),
    fetchPosts({ category: NEWS_CATEGORY, limit: LATEST_NEWS }),
    fetchPosts({ ...ARTICLES, limit: SHORT_READS, offset: AFTER_MOSAIC }),
    fetchPosts({ ...ARTICLES, limit: SPOTLIGHT, offset: AFTER_MOSAIC + SHORT_READS }),
    fetchPosts({ ...ARTICLES, limit: 6, offset: AFTER_MOSAIC + SHORT_READS + SPOTLIGHT }),
    fetchPosts({ ...ARTICLES, limit: 5, sort: "popular" }),
    fetchSeries(),
    fetchCategories(),
  ]);

  const [hero, ...cards] = feed.items;

  return (
    <div className="mx-auto max-w-[1320px] px-10 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={siteJsonLd(locale, t.spotlightLead)} />

      {/* Порядок задан макетом ленты: свежий выпуск сразу под шапкой,
          следом бегущая строка рубрик, и только потом — мозаика остальных.
          Персональная выдача идёт после неё: она разная у разных читателей
          и не годится на роль первого, что видит и человек, и краулер. */}
      <Hero post={hero} locale={locale} />

      <CategoryMarquee categories={categories} locale={locale} />

      {/* Новости — сразу под рубриками: последнее, что случилось, видно в
          первом экране и не тонет в ленте статей (D-09, N-01). */}
      {news.items.length > 0 ? <LatestNews news={news.items} locale={locale} /> : null}

      {cards.length > 0 ? (
        <section className="py-16">
          <SectionHead title={t.feedTitle} hint={t.feedHint}>
            <span className="flex-1" />
            <Link
              href={localizedPath("/blog", locale)}
              className="text-[14px] font-bold text-[var(--color-accent-700)]"
            >
              {t.allArticles} →
            </Link>
          </SectionHead>
          <PostMosaic posts={cards} locale={locale} fallbackKicker={t.lab} />
        </section>
      ) : null}

      <div className="border-y border-[var(--color-divider)] py-11">
        <PersonalRecommendations surface="home_carousel" locale={locale} />
      </div>

      {shortReads.items.length > 0 ? <ShortReads posts={shortReads.items} locale={locale} /> : null}

      {spotlight.items.length > 0 ? <Spotlight posts={spotlight.items} locale={locale} /> : null}

      <PopularAndIndex
        popular={popular.items}
        categories={categories}
        locale={locale}
      />

      {series.length > 0 ? <SeriesIndex series={series} locale={locale} /> : null}

      {archive.items.length > 0 ? <ArchiveSection posts={archive.items} locale={locale} /> : null}

      <LetterAndAuthor feed={feed} series={series} locale={locale} />
    </div>
  );
}
