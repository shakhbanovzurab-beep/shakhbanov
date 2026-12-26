import { SITE_URL } from "@/shared/lib/seo";

/**
 * Единый граф сущностей издателя.
 *
 * Раньше `Organization` существовала только вложенной заглушкой внутри
 * `BlogPosting.publisher` — два поля, `name` и `url`, заново объявленные на
 * каждой странице. Для поисковика и для LLM это строка, а не сущность: без
 * `@id` её нечем связать между страницами, без `logo` она не проходит
 * требования Article к издателю, а без `sameAs` её невозможно сопоставить с
 * известным профилем. Ровно то же было с автором.
 *
 * Здесь узлы объявляются один раз и получают постоянные `@id`, на которые
 * ссылаются страницы. Так граф становится связным: статья знает издателя,
 * издатель — сайт, сайт — автора.
 */

/** Постоянные идентификаторы узлов. Меняться не должны: на них ссылаются. */
export const ORGANIZATION_ID = `${SITE_URL.origin}/#organization`;
export const WEBSITE_ID = `${SITE_URL.origin}/#website`;

/** Адрес страницы автора как идентификатор его сущности. */
export function personId(slug: string): string {
  return `${SITE_URL.origin}/author/${slug}#person`;
}

/**
 * Проверенные профили издателя в других сервисах.
 *
 * `sameAs` — главный механизм, которым поисковик и LLM связывают строку
 * «shakhbanov.org» с известной им сущностью. Именно поэтому сюда нельзя
 * вписывать правдоподобные адреса: непроверенная ссылка на чужой или
 * несуществующий профиль — это ложное утверждение о личности, а не
 * недостающая оптимизация.
 *
 * Значение приходит из окружения списком через запятую и по умолчанию пусто:
 * пока владелец не подтвердил профили, свойство не выводится вовсе.
 */
function profiles(): string[] {
  const raw = process.env.NEXT_PUBLIC_SAME_AS ?? "";
  return raw
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item.startsWith("https://"));
}

/** Узел издателя. */
export function organizationNode() {
  const sameAs = profiles();
  return {
    "@type": "Organization",
    "@id": ORGANIZATION_ID,
    name: "shakhbanov.org",
    url: SITE_URL.origin,
    logo: {
      "@type": "ImageObject",
      url: new URL("/logo.svg", SITE_URL).href,
    },
    ...(sameAs.length > 0 ? { sameAs } : {}),
  };
}

/** Узел сайта. */
export function websiteNode(description: string, inLanguage: string) {
  return {
    "@type": "WebSite",
    "@id": WEBSITE_ID,
    name: "shakhbanov.org",
    url: SITE_URL.origin,
    description,
    inLanguage,
    publisher: { "@id": ORGANIZATION_ID },
    potentialAction: {
      "@type": "SearchAction",
      target: {
        "@type": "EntryPoint",
        urlTemplate: `${SITE_URL.origin}/search?q={search_term_string}`,
      },
      "query-input": "required name=search_term_string",
    },
  };
}

/**
 * Узел автора.
 *
 * `jobTitle` и `knowsAbout` заполняются только из того, что действительно
 * известно о человеке: должность берётся из его же биографии, темы — из
 * разделов, в которых он публикуется. Придумывать регалии нельзя.
 *
 * `extraSameAs` — профили, подтверждённые самим владельцем в коде страницы
 * (см. `features/about`). Они складываются с профилями из окружения, а не
 * заменяют их, и дублей не дают: `sameAs` с одним адресом дважды поисковик
 * читает как небрежность разметки.
 */
export function personNode(
  author: {
    slug: string;
    display_name: string;
    bio?: string | null;
    avatar_url?: string | null;
  },
  extraSameAs: readonly string[] = [],
) {
  const sameAs = [...new Set([...profiles(), ...extraSameAs])];
  return {
    "@type": "Person",
    "@id": personId(author.slug),
    name: author.display_name,
    url: `${SITE_URL.origin}/author/${author.slug}`,
    ...(author.bio ? { description: author.bio } : {}),
    ...(author.avatar_url ? { image: author.avatar_url } : {}),
    ...(sameAs.length > 0 ? { sameAs } : {}),
  };
}
