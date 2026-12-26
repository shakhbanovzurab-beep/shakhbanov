/** Юридические документы сайта: адреса и форма документа. */

export const LEGAL_SLUGS = [
  "privacy",
  "consent",
  "newsletter",
  "publication",
  "cookies",
  "recommendations",
  "offer",
] as const;

export type LegalSlug = (typeof LEGAL_SLUGS)[number];

/**
 * Язык документов. Редакция одна — русская: юридическую силу имеет текст, а
 * не его пересказ, поэтому английской версии нет, и `/en/legal/*` — 404.
 */
export const LEGAL_LOCALE = "ru";

/** Адрес документа — всегда русский, с какой бы версии сайта на него ни вели. */
export function legalHref(slug: LegalSlug): string {
  return `/legal/${slug}`;
}

/**
 * Цель ссылки на документ со страницы на языке `locale`: с чужого языка —
 * с `hrefLang`, чтобы переход на русский текст был объявлен, а не случаен.
 */
export function legalTarget(slug: LegalSlug, locale: string): { href: string; hrefLang?: string } {
  return locale === LEGAL_LOCALE
    ? { href: legalHref(slug) }
    : { href: legalHref(slug), hrefLang: LEGAL_LOCALE };
}

export type LegalSection = {
  heading: string;
  paragraphs: string[];
};

export type LegalDocument = {
  slug: LegalSlug;
  title: string;
  lead: string;
  /** Дата редакции в формате ISO — из неё же берётся dateModified. */
  updated: string;
  sections: LegalSection[];
};
