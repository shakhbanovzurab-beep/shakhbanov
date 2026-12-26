/**
 * Сериализует JSON-LD для вставки в <script>.
 *
 * `<` экранируется в `\u003c`: без этого строка `</script>` внутри данных
 * закрыла бы тег и превратила бы содержимое статьи в исполняемую разметку.
 * Разделители строк U+2028 и U+2029 ломают парсер JavaScript и тоже уходят
 * в escape-последовательности.
 */
export function serializeJsonLd(data: unknown): string {
  return JSON.stringify(data)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

/**
 * Разбирает адрес сайта из окружения.
 *
 * `new URL` бросает на некорректном значении и уронил бы весь рендер,
 * поэтому падение обрабатывается явным откатом на боевой домен.
 */
export function parseSiteUrl(value: string | undefined, fallback: string): URL {
  try {
    return new URL(value ?? fallback);
  } catch {
    return new URL(fallback);
  }
}

/**
 * Разметка страницы-списка: сама коллекция и порядок материалов в ней.
 *
 * `ItemList` сообщает поисковику, что перед ним указатель, а не статья, и в
 * каком порядке идут ссылки. Без него лента, раздел и тег выглядят для
 * краулера одинаковым набором ссылок без смысла.
 */
export function collectionJsonLd({
  name,
  description,
  url,
  items,
}: {
  name: string;
  description: string;
  url: string;
  items: { title: string; url: string }[];
}) {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name,
    description,
    url,
    mainEntity: {
      "@type": "ItemList",
      numberOfItems: items.length,
      itemListElement: items.map((item, index) => ({
        "@type": "ListItem",
        position: index + 1,
        name: item.title,
        url: item.url,
      })),
    },
  };
}

/**
 * Хлебные крошки страницы.
 *
 * Google рисует ими путь вместо голого адреса в выдаче, а Яндекс строит по
 * ним навигационную цепочку — поэтому крошки нужны и разметкой, и в вёрстке.
 */
export function breadcrumbsJsonLd(crumbs: { name: string; url: string }[]) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((crumb, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: crumb.name,
      item: crumb.url,
    })),
  };
}
