import { describe, expect, it } from "vitest";

import { toMarkdown } from "./markdown";

/** Содержимое поля редактора в виде узла, каким его видит `toMarkdown`. */
function field(html: string): HTMLElement {
  const root = document.createElement("div");
  root.innerHTML = html;
  return root;
}

/**
 * Редактор комментария показывает разметку, а на сервер уходит Markdown.
 *
 * Проверка держит границу: всё, что редактор умеет создать, переводится, а
 * чужая вёрстка из буфера сводится к тексту. Экранирование — не косметика:
 * без него `*` из текста читателя стал бы курсивом уже на сервере.
 */
describe("toMarkdown", () => {
  it("переводит выделение, код и ссылку", () => {
    expect(toMarkdown(field("<p><strong>жирный</strong></p>"))).toBe("**жирный**");
    expect(toMarkdown(field("<p><em>курсив</em></p>"))).toBe("*курсив*");
    expect(toMarkdown(field("<p><code>x = 1</code></p>"))).toBe("`x = 1`");
    expect(toMarkdown(field('<p><a href="https://e.com">тут</a></p>'))).toBe(
      "[тут](https://e.com)",
    );
  });

  it("переводит заголовки, цитату и списки", () => {
    expect(toMarkdown(field("<h2>Заголовок</h2>"))).toBe("## Заголовок");
    expect(toMarkdown(field("<blockquote>мысль</blockquote>"))).toBe("> мысль");
    expect(toMarkdown(field("<ul><li>раз</li><li>два</li></ul>"))).toBe("- раз\n- два");
    expect(toMarkdown(field("<ol><li>раз</li><li>два</li></ol>"))).toBe("1. раз\n2. два");
  });

  it("экранирует символы разметки из текста читателя", () => {
    expect(toMarkdown(field("<p>5 * 3 и [скобка]</p>"))).toBe("5 \\* 3 и \\[скобка\\]");
  });

  it("сводит чужую вёрстку к тексту", () => {
    const pasted = '<p><span style="color:red">цвет</span><table><tr><td>я</td></tr></table></p>';
    const result = toMarkdown(field(pasted));
    expect(result).toContain("цвет");
    expect(result).not.toContain("<");
    expect(result).not.toContain("style");
  });

  it("держит соседей по строке в одном абзаце", () => {
    // execCommand оборачивает выделение прямо среди текстовых узлов; разбитый
    // на блоки результат разорвал бы фразу посередине.
    expect(toMarkdown(field("начало <b>середина</b> конец"))).toBe("начало **середина** конец");
  });

  it("не превращает пустые строки редактора в абзацы", () => {
    expect(toMarkdown(field("<p>раз</p><div><br></div><div><br></div><p>два</p>"))).toBe(
      "раз\n\nдва",
    );
  });

  it("отдаёт пустую строку для пустого поля", () => {
    expect(toMarkdown(field(""))).toBe("");
    expect(toMarkdown(field("<div><br></div>"))).toBe("");
  });
});
