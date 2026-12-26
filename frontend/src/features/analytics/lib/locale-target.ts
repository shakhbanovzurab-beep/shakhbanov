import type { Locale } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";

/**
 * Куда ведёт переключатель языка: адрес той же страницы на другом языке или
 * `null`, если такой версии нет (D-05, T-60).
 *
 * Источник правды — объявления самой страницы, а не догадка по адресу. Слаг
 * принадлежит языковой версии (CLAUDE.md §5.1): у статьи `/blog/ponyatie-vektora`
 * английская версия живёт по `/en/blog/what-is-a-vector`, а не по
 * `/en/blog/ponyatie-vektora`. Подставить префикс к русскому адресу значило бы
 * вести читателя в лишний переход или в 404. Страница уже знает свои версии:
 * они стоят в `<link rel="alternate" hreflang>` её заголовка.
 *
 * Правила по порядку:
 * 1. Страница объявила версию на нужном языке — ведём туда.
 * 2. Страница объявила языки, но не этот, или канонична одна, без версий, —
 *    перевода нет, ссылки нет.
 * 3. Ни того ни другого — служебная страница (вход, кабинет, поиск): она
 *    существует на обоих языках по одному и тому же пути.
 */
export function readLocaleTarget(doc: Document, pathname: string, target: Locale): string | null {
  const declared = doc.head.querySelector<HTMLLinkElement>(
    `link[rel="alternate"][hreflang="${target}"]`,
  );
  if (declared) {
    const url = new URL(declared.href, doc.baseURI);
    return `${url.pathname}${url.search}`;
  }
  const hasVersions = doc.head.querySelector('link[rel="alternate"][hreflang]') !== null;
  const isCanonical = doc.head.querySelector('link[rel="canonical"]') !== null;
  return hasVersions || isCanonical ? null : localizedPath(pathname, target);
}

/**
 * Разделы, где у страницы может не быть версии на другом языке.
 *
 * Сервер заголовок страницы не читает, поэтому для них переключатель в
 * серверном HTML ссылки не несёт — краулер находит версии по hreflang, а
 * читатель получает ссылку, как только браузер прочтёт заголовок.
 */
const PER_LOCALE_SECTIONS = ["/blog/", "/category/", "/tag/", "/series/", "/author/", "/legal/"];

/** Тот же ответ без документа — для серверной отрисовки и гидратации. */
export function guessLocaleTarget(pathname: string, target: Locale): string | null {
  const bare = localizedPath(pathname, "ru");
  if (PER_LOCALE_SECTIONS.some((prefix) => bare.startsWith(prefix))) return null;
  return localizedPath(bare, target);
}

/**
 * Подписка на смену заголовка: при переходе внутри языка Next меняет
 * `<link rel="alternate">` вместе со страницей, и переключатель обязан
 * увидеть новые версии, а не те, что были у прошлой статьи.
 */
export function subscribeHead(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange);
  observer.observe(document.head, { childList: true, subtree: true, attributes: true });
  return () => observer.disconnect();
}


