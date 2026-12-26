import { describe, expect, it } from "vitest";

import { categoryPath, isNews, postPath, postSection } from "./post-path";

/**
 * Адрес материала зависит от его рубрики (D-09): новость живёт в `/news`,
 * статья — в `/blog`. Ошибка здесь отправила бы каждую ссылку на новость
 * через лишний 301, а ссылку на статью — в 404.
 */
describe("адрес материала", () => {
  const news = { slug: "python-3-15", category: { slug: "news" } };
  const article = { slug: "deploy-airflow", category: { slug: "deploy" } };

  it("ведёт новость в раздел новостей", () => {
    expect(isNews(news)).toBe(true);
    expect(postSection(news)).toBe("news");
    expect(postPath(news)).toBe("/news/python-3-15");
  });

  it("оставляет статью в блоге, в том числе без рубрики", () => {
    expect(postPath(article)).toBe("/blog/deploy-airflow");
    expect(postPath({ slug: "orphan", category: null })).toBe("/blog/orphan");
    expect(postPath({ slug: "orphan" })).toBe("/blog/orphan");
  });

  it("строит адрес другой языковой версии в том же разделе", () => {
    expect(postPath(news, "python-3-15-released")).toBe("/news/python-3-15-released");
  });

  it("ведёт рубрику новостей сразу в архив, минуя 301", () => {
    expect(categoryPath("news")).toBe("/news");
    expect(categoryPath("deploy")).toBe("/category/deploy");
  });
});
