/*
 * Адрес материала на сайте. Новости живут в своём разделе `/news/{slug}`,
 * всё остальное — в `/blog/{slug}` (D-09 стратегии поиска). Раздел выводится
 * из рубрики материала: других признаков новости нет.
 *
 * Ссылка на материал собирается только здесь. Пока адрес вписывали по месту,
 * в нём не было раздела, и новость с карточки вела бы через лишний 301.
 */

/** Слаг рубрики новостей — совпадает с `NEWS_CATEGORY` бэкенда. */
export const NEWS_CATEGORY = "news";

export type PostSection = "news" | "blog";

type Categorised = { category?: { slug: string } | null };

/** Новость ли материал: решает рубрика. */
export function isNews(post: Categorised): boolean {
  return post.category?.slug === NEWS_CATEGORY;
}

/** Раздел адреса материала. */
export function postSection(post: Categorised): PostSection {
  return isNews(post) ? "news" : "blog";
}

/**
 * Путь страницы рубрики. Рубрика новостей — это архив `/news`: адрес
 * `/category/news` отвечает 301 туда, и ссылка сразу ведёт на итоговый адрес.
 */
export function categoryPath(slug: string): string {
  return slug === NEWS_CATEGORY ? "/news" : `/category/${slug}`;
}

/**
 * Путь материала без префикса языка — его добавляет `localizedPath`.
 * `slug` передаётся, когда нужен адрес другой языковой версии того же материала.
 */
export function postPath(post: Categorised & { slug: string }, slug: string = post.slug): string {
  return `/${postSection(post)}/${slug}`;
}
