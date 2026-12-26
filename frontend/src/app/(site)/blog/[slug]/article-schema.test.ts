import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

/**
 * Тип разметки статьи.
 *
 * `NewsArticle` — отдельный тип Schema.org со своими правами: он попадает в
 * новостные выдачи и агрегаторы, куда `BlogPosting` не попадает никогда.
 * Обратное тоже верно: поставить его руководству по установке Airflow было бы
 * неправдой, а неправда в разметке стоит дороже её отсутствия.
 *
 * Тест читает модуль разметки, а не вызывает функцию: `articleType` не
 * экспортируется, и экспортировать её ради теста значило бы расширить открытую
 * часть модуля ради проверки. Проверяется то, что легко потерять при правке, — что тип
 * выбирается, а не прибит гвоздями.
 */

const PAGE = readFileSync(fileURLToPath(new URL("./article-schema.ts", import.meta.url)), "utf8");

describe("разметка статьи", () => {
  it("выбирает тип по разделу, а не ставит один на всё", () => {
    expect(PAGE).toContain('"@type": articleType(post)');
    expect(PAGE).not.toContain('"@type": "BlogPosting",');
  });

  it("знает оба типа", () => {
    expect(PAGE).toContain('"NewsArticle" | "BlogPosting"');
  });

  it("опознаёт новости по рубрике через общий помощник адреса", () => {
    expect(PAGE).toContain("isNews(post) ?");
    expect(PAGE).toContain("postPath(post)");
  });
});
