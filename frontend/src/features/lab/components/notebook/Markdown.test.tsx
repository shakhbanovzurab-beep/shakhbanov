import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { Markdown } from "./Markdown";

/**
 * Markdown-ячейка ноутбука: характеризационный набор перед разрезом.
 *
 * Один текст со всеми видами блоков — заголовки, абзацы с разметкой,
 * цитата, списки с вложенностью, таблица, картинки с безопасным и опасным
 * адресом, разделитель и код — и снимок того, во что он превращается.
 */

const SOURCE = [
  "# Заголовок",
  "## Подзаголовок",
  "Абзац с **жирным**, *курсивом* и `кодом`.",
  "продолжение абзаца",
  "",
  "> цитата",
  "",
  "- пункт",
  "  - вложенный",
  "* ещё пункт",
  "",
  "1. первый",
  "2) второй",
  "",
  "| a | b |",
  "|---|:-:|",
  "| 1 | 2 |",
  "| 3 | 4 |",
  "",
  "![схема](/static/scheme.png)",
  "![опасно](javascript:alert(1))",
  "---",
  "```python",
  "print('привет')",
  "```",
  "```",
  "незакрытый код",
].join("\n");

afterEach(cleanup);

describe("markdown ячейки", () => {
  it("превращает текст во все виды блоков", () => {
    expect(render(<Markdown source={SOURCE} />).container.innerHTML).toMatchSnapshot();
  });

  it("не ломается на пустом тексте и одиночной строке", () => {
    expect(render(<Markdown source="" />).container.innerHTML).toMatchSnapshot("пусто");
    cleanup();
    expect(render(<Markdown source="#### Четвёртый" />).container.innerHTML).toMatchSnapshot("строка");
  });
});
