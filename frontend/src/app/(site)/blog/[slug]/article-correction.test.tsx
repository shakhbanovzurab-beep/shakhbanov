import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { CorrectionNotice } from "@/features/posts/components/CorrectionNotice";
import type { PostCorrection, PostDetail } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { buildJsonLd } from "./article-schema";

/**
 * Опровергнутая новость (N-02): блок над текстом и `correction` в разметке.
 *
 * Статья с ошибкой не удаляется. Читатель видит, когда, что было неверно и
 * что верно, а поисковик получает ту же запись как `CorrectionComment` —
 * разметка описывает только то, что есть на странице.
 */

afterEach(cleanup);

const CORRECTION: PostCorrection = {
  on: "2026-10-15",
  wrong: "Модель доступна всем пользователям.",
  right: "Модель доступна только в API для корпоративных клиентов.",
};

const NEWS: PostDetail = {
  id: "1",
  slug: "anthropic-vypustila-model",
  title: "Anthropic выпустила модель",
  lead: "Модель доступна в API.",
  locale: "ru",
  category: { id: "c", slug: "news", name: "Новости", accent_color: null },
  series: null,
  cover_url: null,
  published_at: "2026-10-12T10:00:00Z",
  reading_time_minutes: 2,
  difficulty: 1,
  is_new: false,
  stats: {
    views: 0,
    unique_readers: 0,
    favorites: 0,
    comments: 0,
    reactions: 0,
    completion_rate: 0,
    avg_scroll_depth: 0,
    avg_dwell_seconds: 0,
  },
  body_html: "<p>Текст.</p>",
  toc: [],
  author: { id: "a", display_name: "Зураб", slug: "zurab", avatar_url: null, bio: null },
  tags: [],
  word_count: 100,
  code_block_count: 0,
  math_block_count: 0,
  canonical_url: null,
  is_indexable: true,
  seo_title: "Anthropic выпустила модель",
  seo_description: "Модель доступна в API.",
  og_title: null,
  og_description: null,
  og_image_url: null,
  available_locales: ["ru"],
  locale_slugs: { ru: "anthropic-vypustila-model" },
  updated_at: "2026-10-15T10:00:00Z",
  content_updated_at: "2026-10-15T10:00:00Z",
  audio: null,
  correction: CORRECTION,
};

function articleNode(post: PostDetail): Record<string, unknown> {
  const graph = buildJsonLd(post, getDictionary("ru"), "ru")["@graph"];
  return graph[0] as Record<string, unknown>;
}

describe("опровергнутая новость", () => {
  it("показывает блок: когда, что было неверно и что верно", () => {
    render(<CorrectionNotice correction={CORRECTION} locale="ru" />);

    expect(screen.getByRole("complementary", { name: /Опровержение/ })).toBeTruthy();
    expect(screen.getByText(CORRECTION.wrong)).toBeTruthy();
    expect(screen.getByText(CORRECTION.right)).toBeTruthy();
    expect(document.querySelector("time")?.getAttribute("dateTime")).toBe("2026-10-15");
  });

  it("объявляет опровержение в разметке новости как CorrectionComment", () => {
    const node = articleNode(NEWS);

    expect(node["@type"]).toBe("NewsArticle");
    expect(node.correction).toMatchObject({
      "@type": "CorrectionComment",
      datePublished: "2026-10-15",
    });
    expect(JSON.stringify(node.correction)).toContain(CORRECTION.right);
  });

  it("без опровержения поля в разметке нет", () => {
    expect(articleNode({ ...NEWS, correction: null })).not.toHaveProperty("correction");
  });
});
