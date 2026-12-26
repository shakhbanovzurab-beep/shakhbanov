import "server-only";

import { apiFetch, apiFetchOptional } from "@/shared/api/client";
import type { CategoryRead, SeriesRead, TagRead } from "@/shared/api/types";

const REVALIDATE = 300;

/** Разделы блога со счётчиками материалов. */
export function fetchCategories(): Promise<CategoryRead[]> {
  return apiFetch<CategoryRead[]>("/taxonomy/categories", {
    revalidate: REVALIDATE,
    tags: ["taxonomy"],
  });
}

/** Серии материалов. */
export function fetchSeries(): Promise<SeriesRead[]> {
  return apiFetch<SeriesRead[]>("/taxonomy/series", {
    revalidate: REVALIDATE,
    tags: ["taxonomy"],
  });
}

/** Теги, отсортированные по числу материалов. */
export function fetchTags(limit = 100): Promise<TagRead[]> {
  return apiFetch<TagRead[]>(`/taxonomy/tags?limit=${limit}`, {
    revalidate: REVALIDATE,
    tags: ["taxonomy"],
  });
}

/** Один тег со счётчиком; null, если такого тега нет. */
export function fetchTag(slug: string): Promise<TagRead | null> {
  return apiFetchOptional<TagRead>(`/taxonomy/tags/${slug}`, {
    revalidate: REVALIDATE,
    tags: ["taxonomy"],
  });
}
