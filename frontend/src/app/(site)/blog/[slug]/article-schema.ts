import type { Locale, PostCorrection, PostDetail } from "@/shared/api/types";
import type { Dictionary } from "@/shared/i18n/dictionary";
import { ORGANIZATION_ID, WEBSITE_ID, organizationNode, personId, personNode } from "@/shared/lib/entity";
import { absoluteUrl, ogImage } from "@/shared/lib/seo";
import { isNews, postPath } from "@/shared/lib/post-path";

/*
 * Разметка Schema.org страницы статьи — сборка данных, а не отрисовка, поэтому
 * живёт рядом со страницей отдельным модулем: страница рисует, модуль
 * описывает её поисковику.
 */

/**
 * Тип разметки статьи: новость или запись блога.
 *
 * Различие не косметическое. `NewsArticle` — отдельный тип Schema.org со
 * своими правами: он попадает в новостные выдачи и агрегаторы, куда
 * `BlogPosting` не попадает никогда. Ставить его руководству по установке
 * Airflow было бы неправдой, поэтому тип выбирается по разделу, а не по
 * свежести материала.
 */
function articleType(post: PostDetail): "NewsArticle" | "BlogPosting" {
  return isNews(post) ? "NewsArticle" : "BlogPosting";
}

/**
 * Хлебные крошки: у статьи — «Главная → Блог → раздел», у новости —
 * «Главная → Новости» (N-01, L-05). Рубрика новости и есть её раздел `/news`,
 * поэтому третьего звена у неё нет.
 */
function trail(post: PostDetail, t: Dictionary, locale: Locale) {
  const home = { name: t.home, item: absoluteUrl("/", locale) };
  if (isNews(post)) return [home, { name: t.news, item: absoluteUrl("/news", locale) }];
  const crumbs = [home, { name: t.articles, item: absoluteUrl("/blog", locale) }];
  if (post.category) {
    crumbs.push({
      name: post.category.name,
      item: absoluteUrl(`/category/${post.category.slug}`, locale),
    });
  }
  return crumbs;
}

/**
 * Разметка Schema.org для статьи и хлебных крошек.
 *
 * Вынесена из компонента: сам по себе это не рендер, а сборка данных, и
 * держать её внутри страницы значило мешать в одной функции два занятия.
 */
export function buildJsonLd(post: PostDetail, t: Dictionary, locale: Locale) {
  const url = absoluteUrl(postPath(post), locale);
  const crumbs = [...trail(post, t, locale), { name: post.title, item: url }].map(
    (crumb, index) => ({ "@type": "ListItem", position: index + 1, ...crumb }),
  );

  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": articleType(post),
        "@id": `${url}#article`,
        headline: post.title,
        description: post.seo_description,
        url,
        datePublished: post.published_at,
        ...(post.content_updated_at && post.content_updated_at !== post.published_at
          ? { dateModified: post.content_updated_at }
          : {}),
        inLanguage: post.locale,
        wordCount: post.word_count,
        timeRequired: `PT${post.reading_time_minutes}M`,
        image: ogImage(locale, post.og_image_url ?? post.cover_url, post.slug),
        articleSection: post.category?.name,
        keywords: post.tags.map((tag) => tag.name),
        // Ссылки, а не повторные объявления: узлы издателя и автора живут в
        // одном месте и связывают страницы между собой через @id.
        author: { "@id": personId(post.author.slug) },
        publisher: { "@id": ORGANIZATION_ID },
        isPartOf: { "@id": WEBSITE_ID },
        mainEntityOfPage: { "@type": "WebPage", "@id": url },
        // Озвучка объявлена свойством самой статьи, а не отдельной сущностью:
        // это та же статья, прочитанная вслух, и поисковику важно именно это
        // отношение — оно даёт право предложить её голосовому помощнику и
        // показать значок звука в выдаче.
        ...(post.audio
          ? {
              audio: {
                "@type": "AudioObject",
                contentUrl: post.audio.url,
                encodingFormat: "audio/mpeg",
                duration: isoDuration(post.audio.duration_seconds),
                contentSize: String(post.audio.size_bytes),
                name: post.title,
                inLanguage: post.locale,
                description: post.seo_description,
              },
            }
          : {}),
        // Опровержение (N-02, §8 стратегии): та же запись, что в блоке над
        // текстом, — разметка описывает только то, что есть на странице.
        ...(post.correction ? { correction: correctionNode(post.correction, t) } : {}),
      },
      personNode(post.author),
      organizationNode(),
      { "@type": "BreadcrumbList", "@id": `${url}#breadcrumbs`, itemListElement: crumbs },
    ],
  };
}

/** `CorrectionComment`: дата и текст опровержения — что было неверно и что верно. */
export function correctionNode(correction: PostCorrection, t: Dictionary) {
  return {
    "@type": "CorrectionComment",
    datePublished: correction.on,
    text: `${t.correctionWrong}: ${correction.wrong} ${t.correctionRight}: ${correction.right}`,
  };
}

/**
 * Длительность в формате ISO 8601 — том, которого ждёт Schema.org.
 *
 * `PT18M24S` вместо 1104: секунды в разметке читаются как секунды только
 * человеком, а валидатор требует продолжительность.
 */
function isoDuration(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(whole / 60);
  return `PT${minutes > 0 ? `${minutes}M` : ""}${whole % 60}S`;
}
