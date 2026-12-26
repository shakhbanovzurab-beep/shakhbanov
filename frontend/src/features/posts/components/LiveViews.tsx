"use client";

import { useEffect, useState } from "react";

import type { Locale } from "@/shared/api/types";
import { formatViews } from "@/shared/lib/format";

/**
 * Счётчик просмотров, обновляемый после гидратации.
 *
 * Тело статьи кэшируется — текст меняется редко, и держать его в кэше
 * правильно. Просмотры в том же ответе застывали бы на момент попадания в
 * кэш. Раньше их брали отдельным некэшируемым запросом на сервере, но любой
 * `no-store`-fetch в маршруте отменяет статический рендер всей страницы.
 *
 * Поэтому сервер отдаёт значение из кэша статьи, а браузер заменяет его
 * свежим. Разметка не прыгает: число уже стоит в HTML, меняется только текст.
 */
export function LiveViews({
  slug,
  fallback,
  locale,
}: {
  slug: string;
  fallback: number;
  locale: Locale;
}) {
  const [views, setViews] = useState(fallback);

  useEffect(() => {
    const controller = new AbortController();

    // Свежее значение — украшение поверх уже отрисованного числа: любая
    // ошибка просто оставляет значение из кэша статьи. Проверка `aborted`
    // нужна потому, что разбор тела продолжается и после отмены запроса.
    fetch(`/api/v1/posts/${slug}/stats?locale=${locale}`, { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((data: { views?: number } | null) => {
        if (controller.signal.aborted) return;
        if (typeof data?.views === "number") setViews(data.views);
      })
      .catch(() => {
        // Счётчик необязателен: остаёмся на значении из кэша.
      });

    return () => controller.abort();
  }, [slug, locale]);

  return <>{formatViews(views, locale)}</>;
}
