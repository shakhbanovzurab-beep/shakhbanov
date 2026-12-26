import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { fetchPosts } from "@/features/posts/api/queries";
import { PostCard } from "@/features/posts/components/PostCard";
import { fetchSeries } from "@/features/taxonomy/api/queries";
import { getDictionary } from "@/shared/i18n/dictionary";
import { JsonLd } from "@/shared/ui/JsonLd";
import { resolveLocale } from "@/shared/lib/locale";
import { absoluteUrl, alternates, ogImage } from "@/shared/lib/seo";
import { SectionHeading } from "@/shared/ui/SectionHeading";
import { postPath } from "@/shared/lib/post-path";

// Страница одинакова для всех читателей, поэтому её HTML кэшируется и
// пересобирается по расписанию либо по сигналу публикации.
export const revalidate = 300;

// Пререндера здесь нет намеренно, пока на сайте больше одного языка.
// `/en/series/...` прокси переписывает в этот же маршрут, и от русской
// версии он отличается только заголовком `x-locale`. Заголовки в статической
// отрисовке недоступны: `resolveLocale()` вызывает `headers()`, и на
// пререндеренном маршруте это роняет отрисовку целиком — несуществующая
// серия отвечала 500 вместо 404. Даже если бы не роняло, один и тот же HTML
// уехал бы в кэш на оба языка. Чтобы вернуть пререндер, локаль должна попасть
// в адрес отдельным сегментом, а не в заголовок.


type PageProps = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const [{ slug }, locale, series] = await Promise.all([params, resolveLocale(), fetchSeries()]);
  const item = series.find((entry) => entry.slug === slug);
  const t = getDictionary(locale);
  if (!item) return { title: t.notFound, robots: { index: false } };

  const description = item.description ?? t.seriesDescribe.replace("{name}", item.title);
  return {
    title: item.title,
    description,
    alternates: alternates(`/series/${item.slug}`, locale),
    robots: item.post_count > 0 ? undefined : { index: false, follow: true },
    openGraph: { type: "website", title: item.title, description, images: [ogImage(locale)] },
  };
}

export default async function SeriesPage({ params }: PageProps) {
  const [{ slug }, locale, series] = await Promise.all([params, resolveLocale(), fetchSeries()]);
  const item = series.find((entry) => entry.slug === slug);
  if (!item) notFound();

  const t = getDictionary(locale);
  const posts = await fetchPosts({ series: slug, limit: 50 });

  // ItemList сообщает поисковику порядок чтения — для серии это главное.
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    name: item.title,
    description: item.description ?? undefined,
    numberOfItems: posts.items.length,
    itemListElement: posts.items.map((post, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: post.title,
      url: absoluteUrl(postPath(post), locale),
    })),
  };

  return (
    <div className="shell pt-12">
      <JsonLd data={jsonLd} />
      <SectionHeading
        as="h1"
        kicker={t.seriesWord}
        title={item.title}
        hint={item.description ?? t.seriesLead}
      />
      <ol className="space-y-3">
        {posts.items.map((post, index) => (
          <li key={post.id} className="flex gap-4">
            <span className="mt-6 font-mono text-[16px] opacity-55">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div className="flex-1">
              <PostCard post={post} locale={locale} size="compact" />
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
