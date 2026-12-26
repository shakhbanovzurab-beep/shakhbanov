import type { Metadata } from "next";

import { fetchPost } from "@/features/posts/api/queries";
import type { Locale, PostDetail } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";
import { isCanonicalSlug } from "@/shared/lib/slug";
import { absoluteUrl, alternates, fitTitle, ogImage } from "@/shared/lib/seo";
import { isNews, postPath } from "@/shared/lib/post-path";

/**
 * Метаданные опубликованной статьи: canonical, языковые версии, автор, Open Graph.
 *
 * Отдельно от страницы, как и разметка (`article-schema.ts`): страница решает,
 * есть ли материал, а здесь — как он объявлен поисковику и соцсетям.
 */
export function articleMetadata(post: PostDetail, locale: Locale): Metadata {
  // Новость живёт в `/news`, остальное — в `/blog` (D-09).
  const path = postPath(post);
  const url = absoluteUrl(path, locale);
  // Адрес у каждой языковой версии свой: русская живёт по транслитерации,
  // английская — по английским словам. Пути передаются в alternates картой,
  // иначе hreflang объявил бы обеим один адрес.
  const localePaths = Object.fromEntries(
    Object.entries(post.locale_slugs).map(([item, slug]) => [item, postPath(post, slug)]),
  );

  // Альтернативы — только для языков, на которых материал существует.
  // Страница канонична сама себе на своём языке. Версии «без перевода» под
  // чужим языком нет вовсе: такой адрес отвечает 404 (D-05, T-60).
  // Фид страницы — фид её раздела: у новостей он свой (D-09).
  const feed = isNews(post) ? "/rss.xml?category=news" : "/rss.xml";
  const languages = alternates(path, locale, post.available_locales, feed, localePaths);

  return {
    title: fitTitle(post.seo_title),
    description: post.seo_description,
    // rel=author обязан вести на страницу автора, а не на корень сайта.
    // Макет объявляет автора сайта, и статья наследовала бы его ссылку на
    // главную — при том, что JSON-LD той же страницы указывает на /author/…
    // Документ не должен противоречить сам себе.
    authors: [{ name: post.author.display_name, url: absoluteUrl(`/author/${post.author.slug}`, locale) }],
    alternates: post.canonical_url
      ? { ...languages, canonical: post.canonical_url }
      : languages,
    robots: post.is_indexable ? undefined : { index: false, follow: true },
    openGraph: {
      type: "article",
      title: post.og_title ?? post.seo_title,
      description: post.og_description ?? post.seo_description,
      url,
      publishedTime: post.published_at ?? undefined,
      // Дата правки — только содержательная. `updated_at` двигала любая
      // служебная запись, и все материалы объявляли одинаковый момент
      // изменения, равный времени импорта: сигнал свежести без информации.
      // Когда правок не было, свойство не выводится вовсе — оно совпало бы
      // с датой публикации и ничего бы не сообщало.
      ...(post.content_updated_at && post.content_updated_at !== post.published_at
        ? { modifiedTime: post.content_updated_at }
        : {}),
      authors: [post.author.display_name],
      section: post.category?.name,
      tags: post.tags.map((tag) => tag.name),
      images: [ogImage(locale, post.og_image_url, post.slug)],
    },
    twitter: {
      // Карточка с большой картинкой теперь обеспечена: изображение
      // генерируется для каждого материала из его заголовка и раздела.
      card: "summary_large_image",
      title: post.og_title ?? post.seo_title,
      description: post.og_description ?? post.seo_description,
      images: [ogImage(locale, post.og_image_url, post.slug)],
    },
  };
}

/** Параметры маршрута материала — общие для `/blog/{slug}` и `/news/{slug}`. */
export type ArticleParams = { params: Promise<{ slug: string }> };

export async function articleRouteMetadata({ params }: ArticleParams): Promise<Metadata> {
  const [{ slug }, locale] = await Promise.all([params, resolveLocale()]);
  const missing = { title: getDictionary(locale).postNotFound, robots: { index: false } };
  // `fetchPost` отдаёт материал только на языке страницы (D-05): у статьи без
  // английской версии адрес под `/en` метаданных не получает — это 404.
  const post = isCanonicalSlug(slug) ? await fetchPost(slug) : null;
  if (!post) return missing;

  return articleMetadata(post, locale);
}
