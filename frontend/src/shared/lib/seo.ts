import type { Metadata } from "next";

import type { Locale } from "@/shared/api/types";
import { parseSiteUrl } from "@/shared/lib/json-ld";
import { localizedPath } from "@/shared/lib/locale-path";
import { ENABLED_LOCALES } from "@/shared/lib/locales";

export const SITE_URL = parseSiteUrl(process.env.NEXT_PUBLIC_SITE_URL, "https://shakhbanov.org");

/** Имя сайта, которое шаблон макета дописывает к заголовку страницы. */
export const TITLE_SUFFIX = " — shakhbanov.org";
/** C-01: заголовок в выдаче — не длиннее 60 знаков, ключевая фраза в начале. */
export const TITLE_MAX = 60;

/**
 * Заголовок страницы с именем сайта, только если вместе они укладываются в
 * TITLE_MAX (STRATEGY C-01).
 *
 * Гейт публикации держит `seo_title` в 60 знаках, но шаблон макета дописывает
 * к нему ещё семнадцать — и в выдачу уходило 72. Длинный заголовок идёт
 * абсолютным, без имени сайта: поисковик обрезал бы как раз его, а смысл
 * заголовка важнее подписи.
 */
export function fitTitle(title: string): NonNullable<Metadata["title"]> {
  return title.length + TITLE_SUFFIX.length <= TITLE_MAX ? title : { absolute: title };
}

/**
 * Языки, на которых существует любая страница-указатель сайта.
 *
 * Список берётся из конфигурации, а не задаётся здесь: hreflang, объявляющий
 * версию, которой нет, — обещание поисковику, которое страница не выполняет.
 */
const ALL_LOCALES: readonly Locale[] = ENABLED_LOCALES;

/** Абсолютный адрес страницы на конкретном языке. */
export function absoluteUrl(path: string, locale: Locale = "ru"): string {
  return new URL(localizedPath(path, locale), SITE_URL).href;
}

/**
 * Canonical и hreflang одной страницы.
 *
 * Раньше каждая страница собирала альтернативы сама, и половина из них
 * canonical'илась в корень: английская версия раздела объявляла каноническим
 * русский адрес и выпадала из индекса целиком. Правило одно на весь сайт:
 * страница канонична сама себе на своём языке, а языковые версии знают друг
 * о друге; x-default всегда указывает на русскую — она полная.
 *
 * `locales` сужает набор там, где перевода может не быть: у материала это
 * список реально существующих языковых версий.
 *
 * `localePaths` задаёт путь отдельно для языка, у которого он свой. У страниц
 * указателей путь общий и различается только префиксом, а у материала слаг
 * принадлежит языковой версии: английская статья живёт по английскому
 * адресу, и без этой карты hreflang объявил бы ей транслитерацию русского.
 */
export function alternates(
  path: string,
  locale: Locale,
  locales: readonly Locale[] = ALL_LOCALES,
  feed = "/rss.xml",
  localePaths: Partial<Record<Locale, string>> = {},
): NonNullable<Metadata["alternates"]> {
  const available = locales.length > 0 ? locales : ALL_LOCALES;
  // Страница без перевода на язык читателя канонична своим оригиналом:
  // иначе /en/blog/x с русским текстом стал бы дублем /blog/x.
  const canonicalLocale = available.includes(locale) ? locale : "ru";
  const pathFor = (item: Locale) => localePaths[item] ?? path;

  // hreflang имеет смысл только когда версий больше одной. Одиночная
  // самоссылка ничего не сообщает поисковику и лишь притворяется, что у
  // страницы есть языковые альтернативы.
  const languages: Record<string, string> = {};
  if (available.length > 1) {
    for (const item of available) languages[item] = absoluteUrl(pathFor(item), item);
    languages["x-default"] = absoluteUrl(pathFor("ru"), "ru");
  }

  // Фид объявляется на каждой странице заново. Метаданные Next заменяют
  // блок `alternates` целиком, а не сливают его с макетом: страница, задавшая
  // свой canonical, теряла бы объявленный макетом RSS, и ни браузер, ни
  // читалка не нашли бы подписку.
  return {
    canonical: absoluteUrl(pathFor(canonicalLocale), canonicalLocale),
    ...(Object.keys(languages).length > 0 ? { languages } : {}),
    types: { "application/rss+xml": new URL(feed, SITE_URL).href },
  };
}

/**
 * Адрес страницы списка с номером.
 *
 * Первая страница живёт по чистому адресу без `?page=1`: два адреса с одним
 * содержимым — готовый дубль, а канонизировать его пришлось бы вручную.
 */
export function pageUrl(basePath: string, page: number, query = ""): string {
  const parts = [query, page > 1 ? `page=${page}` : ""].filter(Boolean);
  return parts.length > 0 ? `${basePath}?${parts.join("&")}` : basePath;
}

/**
 * Ссылки rel=prev/next для страницы списка.
 *
 * Google перестал использовать их как сигнал пагинации, а Яндекс использует;
 * стоят они одну строку в разметке, поэтому остаются.
 */
export function paginationLinks(
  basePath: string,
  page: number,
  totalPages: number,
  locale: Locale,
): { rel: string; href: string }[] {
  const links: { rel: string; href: string }[] = [];
  if (page > 1) links.push({ rel: "prev", href: absoluteUrl(pageUrl(basePath, page - 1), locale) });
  if (page < totalPages) {
    links.push({ rel: "next", href: absoluteUrl(pageUrl(basePath, page + 1), locale) });
  }
  return links;
}

/**
 * Адрес социальной карточки страницы.
 *
 * Каждая страница обязана объявить картинку явно: метаданные Next заменяют
 * блок `openGraph` целиком, поэтому страница, задавшая свои title и
 * description, теряла бы картинку, унаследованную от макета. Раньше её не
 * было вовсе — при объявленном `twitter:card=summary_large_image`, то есть
 * сайт обещал карточку с большой картинкой и не давал никакой.
 *
 * `explicit` — собственная картинка материала, если редактор её загрузил.
 *
 * Карточка живёт в языковой версии страницы (`/en/og/…`): текст на картинке
 * обязан быть на языке страницы (I-01), а английский слаг и вовсе находится
 * только среди английских версий.
 */
export function ogImage(locale: Locale, explicit?: string | null, slug?: string): string {
  if (explicit) return new URL(explicit, SITE_URL).href;
  return absoluteUrl(slug ? `/og/${slug}` : "/og", locale);
}
