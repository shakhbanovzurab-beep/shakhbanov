import type { Locale } from "@/shared/api/types";
import {
  ORGANIZATION_ID,
  WEBSITE_ID,
  organizationNode,
  websiteNode,
} from "@/shared/lib/entity";
import { absoluteUrl } from "@/shared/lib/seo";

/** Заголовок и описание главной — по-русски и по-английски. */
export const HOME_META = {
  ru: {
    title: "Зураб Шахбанов — разборы, код и проверка гипотез",
    description:
      "Разбираю статьи, пишу код и проверяю гипотезы на своих данных. " +
      "Статистика, временные ряды, инференс в проде.",
  },
  en: {
    title: "Zurab Shakhbanov — papers taken apart, code, tested hypotheses",
    description:
      "I take papers apart, write code and test hypotheses on my own data. " +
      "Statistics, time series, inference in production.",
  },
} as const;

/**
 * Разметка сайта целиком: имя, автор и строка поиска.
 *
 * `SearchAction` — заявка на строку поиска прямо в выдаче Google; без неё
 * читатель, нашедший блог по имени, ищет внутри него вручную.
 */
export function siteJsonLd(locale: Locale, description: string) {
  const home = absoluteUrl("/", locale);
  // Сайт, издатель и главная в одном графе: узлы ссылаются друг на друга
  // через @id, а не объявляются заново на каждой странице.
  return {
    "@context": "https://schema.org",
    "@graph": [
      websiteNode(description, locale),
      organizationNode(),
      {
        "@type": "WebPage",
        "@id": `${home}#webpage`,
        url: home,
        name: "shakhbanov.org",
        description,
        inLanguage: locale,
        isPartOf: { "@id": WEBSITE_ID },
        about: { "@id": ORGANIZATION_ID },
      },
    ],
  };
}
