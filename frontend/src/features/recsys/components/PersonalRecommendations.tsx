"use client";

import { useEffect, useState } from "react";

import { RecommendationCarousel } from "@/features/recsys/components/RecommendationCarousel";
import type { Locale, RecSurface, RecommendationItem } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/**
 * Персональная выдача recsys, загружаемая после гидратации.
 *
 * Ответ зависит от читателя и потому не кэшируется — на сервере это делало
 * динамической всю страницу, на которой блок стоит. Персональная карусель не
 * нужна ни краулеру, ни первому кадру: она догружается, а страница остаётся
 * общей и кэшируемой.
 *
 * Пустой ответ, выключенная поверхность и сетевая ошибка одинаково означают
 * «блока нет» — страница обязана работать без него.
 */
export function PersonalRecommendations({
  surface,
  locale,
  limit = 8,
}: {
  surface: RecSurface;
  locale: Locale;
  limit?: number;
}) {
  const [items, setItems] = useState<RecommendationItem[]>([]);
  const t = getDictionary(locale);

  useEffect(() => {
    const controller = new AbortController();
    // Язык передаётся явно и обязателен. Этот запрос уходит из браузера, минуя
    // серверный клиент, и без параметра бэкенд определяет язык по
    // `Accept-Language` — то есть по настройкам браузера читателя, а не по
    // странице, которую он открыл. Из-за этого на русской странице у читателя
    // с английским браузером карусель приезжала на английском.
    const params = new URLSearchParams({ surface, limit: String(limit), locale });
    fetch(`/api/v1/recommendations/?${params}`, {
      signal: controller.signal,
      credentials: "same-origin",
    })
      .then((response) => (response.ok ? response.json() : null))
      // Чужой язык не показывается, даже если выдача его вернула (D-05).
      .then((data: { items?: RecommendationItem[] } | null) =>
        setItems((data?.items ?? []).filter((item) => item.post.locale === locale)),
      )
      .catch(() => setItems([]));
    return () => controller.abort();
  }, [surface, limit, locale]);

  if (items.length === 0) return null;

  return (
    <RecommendationCarousel items={items} locale={locale} title={t.recsTitle} hint={t.recsHint} />
  );
}
