import "server-only";

import { apiFetch, apiFetchOptional } from "@/shared/api/client";
import type {
  Page,
  PostCard,
  PostDetail,
} from "@/shared/api/types";
import { keepLocale, ownLocale } from "@/shared/lib/same-locale";

/** Как часто перепроверять кэш публичных списков, в секундах. */
const LIST_REVALIDATE = 60;
const DETAIL_REVALIDATE = 300;

export type PostListParams = {
  category?: string;
  /** Раздел, который убрать из списка: лента статей идёт без новостей (D-09). */
  exclude_category?: string;
  tag?: string;
  series?: string;
  author?: string;
  q?: string;
  sort?: "new" | "popular" | "discussed";
  limit?: number;
  offset?: number;
};

/** Собирает query-строку, опуская пустые значения. */
function toQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

/** Карточка — на языке страницы. */
const cardLocale = (card: PostCard) => card.locale;

/** Страница опубликованных материалов — только на языке страницы. */
export async function fetchPosts(params: PostListParams = {}): Promise<Page<PostCard>> {
  const page = await apiFetch<Page<PostCard>>(`/posts/${toQuery(params)}`, {
    revalidate: LIST_REVALIDATE,
    tags: ["posts"],
  });
  return { ...page, items: await keepLocale(page.items, cardLocale) };
}

/**
 * Материал целиком; null, если он не найден, скрыт или не существует на
 * языке страницы. Последнее — D-05: `/en/blog/…` без английской версии —
 * 404, а не английская оболочка вокруг русского текста.
 */
export async function fetchPost(slug: string): Promise<PostDetail | null> {
  const post = await apiFetchOptional<PostDetail>(`/posts/${slug}`, {
    revalidate: DETAIL_REVALIDATE,
    tags: ["posts", `post:${slug}`],
  });
  return ownLocale(post);
}

/**
 * Соседние материалы серии.
 *
 * Отсутствие материала — не ошибка страницы: она сама решит показать 404.
 * Иначе отказ этого запроса внутри Promise.all превратил бы 404 в 500.
 */
export async function fetchSeriesNeighbours(slug: string): Promise<PostCard[]> {
  const neighbours = await apiFetchOptional<PostCard[]>(`/posts/${slug}/series`, {
    revalidate: DETAIL_REVALIDATE,
    tags: ["posts"],
  });
  return keepLocale(neighbours ?? [], cardLocale);
}

/**
 * Похожие материалы.
 *
 * Не рекомендатель: выдача обязана быть одинаковой для всех и устойчивой во
 * времени — этот блок читают и краулеры, и перелинковка, которая меняется от
 * читателя к читателю, ссылочный вес не передаёт.
 */
export async function fetchRelated(slug: string, limit = 4): Promise<PostCard[]> {
  const related = await apiFetchOptional<PostCard[]>(`/posts/${slug}/related?limit=${limit}`, {
    revalidate: DETAIL_REVALIDATE,
    tags: ["posts"],
  });
  return keepLocale(related ?? [], cardLocale);
}

/**
 * Действующий адрес материала, переехавшего с этого слага.
 *
 * Запрашивается только на пути 404: пока адрес рабочий, лишнего запроса нет.
 */
export async function fetchCurrentSlug(slug: string): Promise<string | null> {
  const resolution = await apiFetchOptional<{ slug: string }>(`/posts/${slug}/canonical`, {
    revalidate: DETAIL_REVALIDATE,
    tags: ["posts"],
  });
  return resolution?.slug ?? null;
}

