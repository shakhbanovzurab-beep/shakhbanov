import { describe, expect, it } from "vitest";

import { TITLE_MAX, TITLE_SUFFIX, alternates, fitTitle } from "./seo";

/**
 * Адрес принадлежит языковой версии: русская статья живёт по транслитерации,
 * английская — по английским словам. Пока путь был один на обе, hreflang
 * объявлял английской версии несуществующий адрес.
 */
describe("alternates", () => {
  it("объявляет каждой языковой версии её собственный адрес", () => {
    const result = alternates("/blog/psychology-crowds", "en", ["ru", "en"], "/rss.xml", {
      ru: "/blog/psihologiya-narodov-i-mass",
      en: "/blog/psychology-crowds",
    });

    expect(result.languages).toMatchObject({
      ru: expect.stringContaining("/blog/psihologiya-narodov-i-mass"),
      en: expect.stringContaining("/en/blog/psychology-crowds"),
      "x-default": expect.stringContaining("/blog/psihologiya-narodov-i-mass"),
    });
  });

  it("канонизирует страницу на её собственный адрес", () => {
    const result = alternates("/blog/psychology-crowds", "en", ["ru", "en"], "/rss.xml", {
      ru: "/blog/psihologiya-narodov-i-mass",
      en: "/blog/psychology-crowds",
    });

    expect(result.canonical).toContain("/en/blog/psychology-crowds");
  });

  it("без карты адресов оставляет путь общим для всех языков", () => {
    const result = alternates("/category/reviews", "ru", ["ru", "en"]);

    expect(result.canonical).toContain("/category/reviews");
    expect(result.languages).toMatchObject({
      en: expect.stringContaining("/en/category/reviews"),
    });
  });

  it("страница без перевода остаётся канонична оригиналом", () => {
    const result = alternates("/blog/ponyatie-vektora", "en", ["ru"]);

    expect(result.canonical).toContain("/blog/ponyatie-vektora");
    expect(result.canonical).not.toContain("/en/");
  });
});

/** C-01: заголовок в выдаче не длиннее 60 знаков вместе с именем сайта. */
describe("fitTitle", () => {
  it("дописывает имя сайта, когда вместе они укладываются в предел", () => {
    const short = "Что такое вектор";
    expect(fitTitle(short)).toBe(short);
    expect(short.length + TITLE_SUFFIX.length).toBeLessThanOrEqual(TITLE_MAX);
  });

  it("длинный заголовок отдаёт целиком и без имени сайта", () => {
    const long = "Установка Apache Airflow на сервер в Docker — гайд 2026";
    expect(fitTitle(long)).toEqual({ absolute: long });
  });
});
