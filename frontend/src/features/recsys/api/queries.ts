import "server-only";

import { apiFetch } from "@/shared/api/client";
import type { RecommendationResponse, RecSurface } from "@/shared/api/types";
import { keepLocale } from "@/shared/lib/same-locale";

/**
 * Персональная выдача для поверхности.
 *
 * Всегда идёт с `withUser`: ответ зависит от читателя, и кэшировать его
 * между пользователями нельзя. Пустой список — нормальный ответ, если
 * поверхность выключена в админке.
 */
export async function fetchRecommendations(
  surface: RecSurface,
  options: { limit?: number; exclude?: string[] } = {},
): Promise<RecommendationResponse | null> {
  const params = new URLSearchParams({ surface });
  if (options.limit) params.set("limit", String(options.limit));
  for (const id of options.exclude ?? []) params.append("exclude", id);

  try {
    const response = await apiFetch<RecommendationResponse>(`/recommendations/?${params}`, {
      withUser: true,
    });
    return { ...response, items: await keepLocale(response.items, (item) => item.post.locale) };
  } catch {
    // Рекомендации — дополнение к странице, а не её условие: молча опускаем блок.
    return null;
  }
}
