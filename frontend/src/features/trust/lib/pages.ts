/**
 * Страницы доверия: «о издании», контакты, редакционная политика, исправления.
 *
 * Реестр намеренно **пуст**. Это не заготовка, про которую забыли, а решение:
 * тексты этих страниц — утверждения о живом человеке и о том, как ведётся
 * издание. Инженер не имеет права их сочинить, а пустая страница доверия хуже
 * её отсутствия: она обещает читателю и поисковику то, чего нет.
 *
 * Пока запись отсутствует, маршрут отвечает 404 и ссылка в футере не
 * появляется — то есть адрес не публикуется и в карту сайта не попадает.
 * Как только владелец заполнит текст, страница появится сама: ни маршрута,
 * ни разметки, ни перелинковки дописывать не придётся.
 *
 * Что нужно от владельца — в `docs/seo/OWNER-DECISIONS.md`, раздел 2.
 */

export const TRUST_SLUGS = ["about", "contact", "editorial-policy", "corrections"] as const;

/**
 * Язык страниц доверия. Тексты пишет владелец, и пишет по-русски: под `/en`
 * страница отвечает 404 и в английский подвал не попадает (D-05, T-60), пока
 * у неё не появится собственный английский текст.
 */
export const TRUST_LOCALE = "ru";

export type TrustSlug = (typeof TRUST_SLUGS)[number];

/** Тип разметки Schema.org, которой описывается страница. */
export type TrustSchema = "AboutPage" | "ContactPage" | "WebPage";

export type TrustSection = {
  heading: string;
  paragraphs: string[];
};

export type TrustPage = {
  slug: TrustSlug;
  title: string;
  lead: string;
  /** Дата редакции в формате ISO. */
  updated: string;
  sections: TrustSection[];
};

/** Какой разметкой описывается каждая страница, когда её текст появится. */
export const TRUST_SCHEMA: Record<TrustSlug, TrustSchema> = {
  about: "AboutPage",
  contact: "ContactPage",
  "editorial-policy": "WebPage",
  corrections: "WebPage",
};

/**
 * Заполненные страницы.
 *
 * Заполняется владельцем. Добавить сюда объект — единственное, что нужно,
 * чтобы страница появилась на сайте, в футере и в карте сайта.
 */
const PAGES: Partial<Record<TrustSlug, TrustPage>> = {};

/** Страница по слагу или `undefined`, если текста ещё нет. */
export function getTrustPage(slug: string): TrustPage | undefined {
  return PAGES[slug as TrustSlug];
}

/** Слаги страниц, у которых есть текст: только они публикуются. */
export function publishedTrustSlugs(): TrustSlug[] {
  return TRUST_SLUGS.filter((slug) => PAGES[slug] !== undefined);
}
