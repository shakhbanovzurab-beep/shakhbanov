import type { Locale } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";
import { parsePage } from "@/shared/lib/pagination";
import { isCanonicalSlug } from "@/shared/lib/slug";

/**
 * Куда ведёт чип раздела в ленте. **Решение владельца** — см.
 * `docs/seo/OWNER-DECISIONS.md`, пункт 4.2.
 *
 * `"section"` — чип ведёт в канонический раздел `/category/{slug}`. Ссылочный
 * вес уходит на индексируемую страницу, которая уже существует, размечена и
 * стоит в карте сайта.
 *
 * `"filter"` — чип остаётся фильтром ленты `/blog?category=…`. Адрес закрыт
 * `noindex`, и весь вес, который лента раздаёт разделам, уходит в никуда.
 *
 * Сейчас на `/blog` четырнадцать чипов ведут в `noindex`-алиас при том, что
 * каноническая таксономия существует. Промежуточное состояние — худшее из
 * двух: страницы разделов есть, а ссылок на них с главной ленты нет.
 */
export const CHIP_TARGET: "section" | "filter" =
  process.env.BLOG_CHIP_TARGET === "filter" ? "filter" : "section";

export type SearchParams = Promise<{ category?: string; tag?: string; sort?: string; page?: string }>;

/** Фильтры списка, приведённые к тому виду, в каком их понимает и API, и адрес. */
export type Filters = { category?: string; tag?: string; sort: "new" | "popular"; page: number };

/**
 * Значение фильтра, годное для запроса к API.
 *
 * Слаг объявлен бэкендом шаблоном `^[a-z0-9-]+$`, и на несовпадение API
 * отвечает 422, а не пустым списком. В пути эта проверка уже стояла, а в
 * строке запроса — нет: `?category=%00` доезжал до API и возвращался
 * пятисоткой. Значение не той формы слагом быть не может, поэтому фильтр по
 * нему не сужает ленту ни до чего — он просто отбрасывается.
 */
export function parseFilter(raw: string | undefined): string | undefined {
  return raw !== undefined && isCanonicalSlug(raw) ? raw : undefined;
}

/** Адрес чипа раздела по выбранному правилу. */
export function chipHref(
  slug: string,
  path: (patch: Partial<Filters>) => string,
  locale: Locale,
): string {
  return CHIP_TARGET === "section"
    ? localizedPath(`/category/${slug}`, locale)
    : path({ category: slug });
}

export function parseFilters(params: Awaited<SearchParams>): Filters {
  return {
    category: parseFilter(params.category),
    tag: parseFilter(params.tag),
    sort: params.sort === "popular" ? "popular" : "new",
    page: parsePage(params.page),
  };
}

/**
 * Строка фильтров без номера страницы.
 *
 * Порядок параметров зафиксирован: иначе один и тот же набор фильтров давал
 * бы разные адреса и разъезжался на дубли в индексе.
 */
export function filterQuery(filters: Filters, patch: Partial<Filters> = {}): string {
  const merged = { ...filters, ...patch };
  const query = new URLSearchParams();
  if (merged.category) query.set("category", merged.category);
  if (merged.tag) query.set("tag", merged.tag);
  if (merged.sort !== "new") query.set("sort", merged.sort);
  return query.toString();
}
