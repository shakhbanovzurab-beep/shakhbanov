import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CodeEditor } from "./CodeEditor";

/**
 * Редактор кода: характеризационный набор правки с клавиатуры перед разрезом.
 *
 * Каждый случай ставит текст и каретку, нажимает клавишу и снимает, каким
 * стал текст и где каретка. Снимок разметки фиксирует подсветку и колонку
 * номеров строк.
 */

const handlers = { onRun: vi.fn(), onRunNext: vi.fn(), onRunInsert: vi.fn() };

function Harness({ initial, readOnly = false, withNext = true }: { initial: string; readOnly?: boolean; withNext?: boolean }) {
  const [value, setValue] = useState(initial);
  return (
    <CodeEditor
      value={value}
      language="python"
      onChange={setValue}
      onRun={handlers.onRun}
      onRunNext={withNext ? handlers.onRunNext : undefined}
      onRunInsert={withNext ? handlers.onRunInsert : undefined}
      readOnly={readOnly}
      label="Код"
    />
  );
}

type Case = { name: string; text: string; from: number; to?: number; key: string; mods?: object; readOnly?: boolean };

const CASES: Case[] = [
  { name: "Tab вставляет отступ", text: "x = 1", from: 0, key: "Tab" },
  { name: "Tab заменяет выделение", text: "abc", from: 0, to: 3, key: "Tab" },
  { name: "Shift+Tab снимает уровень", text: "        y = 2", from: 8, key: "Tab", mods: { shiftKey: true } },
  { name: "Shift+Tab без отступа ничего не делает", text: "z", from: 1, key: "Tab", mods: { shiftKey: true } },
  { name: "Enter сохраняет отступ", text: "    a = 1", from: 9, key: "Enter" },
  { name: "Enter после двоеточия углубляет", text: "for i in x:", from: 11, key: "Enter" },
  { name: "Enter после скобки углубляет", text: "f(", from: 2, key: "Enter" },
  { name: "скобка дописывает пару", text: "print", from: 5, key: "(" },
  { name: "кавычка дописывает пару перед пробелом", text: "x = ", from: 4, key: '"' },
  { name: "пара не дописывается перед буквой", text: "ab", from: 1, key: "(" },
  { name: "пара не дописывается поверх выделения", text: "ab", from: 0, to: 2, key: "[" },
  { name: "закрывающая перешагивается", text: "f()", from: 2, key: ")" },
  { name: "Backspace убирает пустую пару", text: "f()", from: 2, key: "Backspace" },
  { name: "Backspace в конце текста стирает символ", text: "ab", from: 2, key: "Backspace" },
  { name: "в режиме чтения пары нет", text: "x", from: 1, key: "(", readOnly: true },
];

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("редактор кода", () => {
  it("правит текст с клавиатуры так же, как прежде", () => {
    const results = CASES.map(({ name, text, from, to, key, mods, readOnly }) => {
      const view = render(<Harness initial={text} readOnly={readOnly} />);
      const area = view.container.querySelector("textarea") as HTMLTextAreaElement;
      area.setSelectionRange(from, to ?? from);
      const notCancelled = fireEvent.keyDown(area, { key, ...mods });
      const result = { name, value: area.value, caret: [area.selectionStart, area.selectionEnd], defaultPrevented: !notCancelled };
      view.unmount();
      return result;
    });
    expect(results).toMatchSnapshot();
  });

  it("запускает по сочетаниям с Enter, без отдельных обработчиков — onRun", () => {
    const view = render(<Harness initial="SELECT 1" />);
    const area = view.container.querySelector("textarea") as HTMLTextAreaElement;
    for (const mods of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }]) {
      act(() => {
        fireEvent.keyDown(area, { key: "Enter", ...mods });
      });
    }
    const first = { run: handlers.onRun.mock.calls.length, next: handlers.onRunNext.mock.calls.length, insert: handlers.onRunInsert.mock.calls.length };
    view.unmount();
    vi.clearAllMocks();
    const bare = render(<Harness initial="SELECT 1" withNext={false} />);
    const field = bare.container.querySelector("textarea") as HTMLTextAreaElement;
    fireEvent.keyDown(field, { key: "Enter", shiftKey: true });
    fireEvent.keyDown(field, { key: "Enter", altKey: true });
    expect({ first, fallback: handlers.onRun.mock.calls.length, value: field.value }).toMatchSnapshot();
  });

  it("рисует подсветку и номера строк", () => {
    const view = render(<Harness initial={"def f(x):\n    return x * 2  # удвоить\n\nprint(f('a'))"} />);
    expect(view.container.innerHTML.replace(/«r[0-9a-z]+»|:r[0-9a-z]+:/g, "«id»")).toMatchSnapshot();
  });
});
