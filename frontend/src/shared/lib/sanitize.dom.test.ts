import { describe, expect, it } from "vitest";

import { sanitizeUserHtml } from "./sanitize";

/**
 * Вторая линия защиты от XSS в комментариях.
 *
 * Бэкенд уже чистит текст своим средством; здесь проверяется, что регрессия
 * там не доедет до читателя. Список разрешённого закрытый, поэтому тесты
 * держат обе стороны: опасное вырезается, а обычное форматирование остаётся —
 * иначе «защита» тихо съедала бы половину комментариев.
 */
describe("sanitizeUserHtml", () => {
  it.each([
    ["<script>alert(1)</script>", "script"],
    ["<img src=x onerror=alert(1)>", "onerror"],
    ['<a href="javascript:alert(1)">x</a>', "javascript:"],
    ["<iframe src=//evil.example></iframe>", "iframe"],
    ["<svg><animate onbegin=alert(1)></svg>", "onbegin"],
    ['<div style="background:url(javascript:alert(1))">x</div>', "style"],
    ["<form action=//evil.example><button>ok</button></form>", "form"],
    ['<a href="/x" onclick="alert(1)">x</a>', "onclick"],
  ])("вырезает %s", (html, forbidden) => {
    expect(sanitizeUserHtml(html).toLowerCase()).not.toContain(forbidden);
  });

  it("сохраняет форматирование, которое порождает серверный парсер", () => {
    const html =
      '<p><strong>жирный</strong> и <em>курсив</em>, <code>код</code>, ' +
      '<a href="https://example.com" rel="nofollow">ссылка</a></p>' +
      "<ul><li>пункт</li></ul><blockquote>цитата</blockquote>";
    const clean = sanitizeUserHtml(html);

    for (const fragment of ["<strong>", "<em>", "<code>", "<ul>", "<li>", "<blockquote>"]) {
      expect(clean).toContain(fragment);
    }
    expect(clean).toContain('href="https://example.com"');
    expect(clean).toContain('rel="nofollow"');
  });

  it("не пропускает data-атрибуты", () => {
    expect(sanitizeUserHtml('<p data-widget="x">т</p>')).not.toContain("data-widget");
  });

  it("оставляет текст, когда весь HTML запрещён", () => {
    // Комментарий не должен исчезать целиком из-за одной чужой обёртки.
    expect(sanitizeUserHtml("<marquee>важная мысль</marquee>")).toContain("важная мысль");
  });
});
