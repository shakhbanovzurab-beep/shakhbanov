import { describe, expect, it } from "vitest";

import { withRenderedMath } from "./math";

/** Формула в том виде, в каком её отдаёт разбор Markdown. */
function render(tex: string, kind: "inline" | "block" = "block"): string {
  const tag = kind === "block" ? "div" : "span";
  return withRenderedMath(`<${tag} class="math ${kind}">${tex}</${tag}>`);
}

describe("разметка формул", () => {
  it("превращает пометку в разметку KaTeX", () => {
    const html = render("x^2 + y^2 = z^2");
    expect(html).toContain("katex");
    expect(html).toContain('class="art-math"');
  });

  it("разворачивает сущности, которыми markdown-it экранировал TeX", () => {
    // `a < b` приезжает как `a &lt; b`: KaTeX ждёт исходный символ.
    expect(render("a &lt; b")).toContain("katex");
  });

  it("оставляет исходную строку, когда TeX не разобрался", () => {
    // `throwOnError: false` — читателю лучше увидеть строку, чем пустое место.
    expect(render("\\неизвестнаякоманда{x}")).toContain("katex");
  });
});

describe("пояснения к частям формулы", () => {
  it("вешает подсказку и делает часть достижимой с клавиатуры", () => {
    const html = render("\\htmlData{note=Класс нового объекта}{u}");
    expect(html).toContain('data-note="Класс нового объекта"');
    expect(html).toContain('tabindex="0"');
    expect(html).toContain('role="note"');
  });

  it("не теряет пояснение из-за запятой в нём", () => {
    // KaTeX разбирает содержимое `\htmlData` как список через запятую и
    // молча выбрасывает всё, что на список не похоже.
    const html = render("\\htmlData{note=Объект, который классифицируем}{u}");
    expect(html).toContain('data-note="Объект, который классифицируем"');
  });

  it("красит часть формулы классом, а не цветом из TeX", () => {
    // Цвет живёт в теме: вбитый в TeX хекс не переживёт тёмную тему.
    expect(render("\\htmlClass{f-query}{u}")).toContain("f-query");
  });

  it("сочетает цвет и пояснение на одной части", () => {
    const html = render("\\htmlClass{f-query}{\\htmlData{note=Новый объект}{u}}");
    expect(html).toContain("f-query");
    expect(html).toContain('data-note="Новый объект"');
  });
});

describe("что автору формулы делать нельзя", () => {
  /**
   * Проверяется не отсутствие адреса в выводе, а отсутствие живого элемента.
   * Исходный TeX KaTeX всегда кладёт в `<annotation>` — там адрес остаётся
   * текстом и ничего не загружает. Опасна ссылка или картинка, а не строка.
   */
  it("не делает из формулы ссылку", () => {
    // Текст материала пишет роль с наименьшим доверием в редакции, и адрес
    // в нём — это не математика.
    const html = render("\\href{https://example.com}{нажми}");
    expect(html).not.toContain("<a ");
    expect(html).not.toContain("href=");
  });

  it("не подгружает картинку по чужому адресу", () => {
    const html = render("\\includegraphics{https://example.com/pixel.png}");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("src=");
  });
});
