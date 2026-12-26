import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import type { ToolBlock } from "@/features/leo/types";

import { ToolTrace } from "./ToolTrace";

/**
 * Ход работы свёрнут, пока читатель сам его не откроет.
 *
 * Перечень вызовов — это доказательство, а не ответ: он нужен тому, кто
 * проверяет, откуда взялись факты, и мешает тому, кто просто читает. Поэтому
 * по умолчанию видна одна строка, а шаги — под ней.
 */

function tool(name: string, status: ToolBlock["status"] = "ok"): ToolBlock {
  return { type: "tool", tool: name, note: null, status };
}

describe("ToolTrace", () => {
  afterEach(() => {
    cleanup();
  });

  it("прячет шаги за одной строкой со счётом", () => {
    render(<ToolTrace tools={[tool("search_blog"), tool("read_article")]} locale="ru" />);

    const toggle = screen.getByRole("button", { name: "Ход работы · 2" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByText("Поиск по блогу")).toBeNull();
  });

  it("раскрывает шаги по нажатию и зовёт их по-человечески", async () => {
    render(<ToolTrace tools={[tool("search_blog"), tool("read_article")]} locale="ru" />);

    await userEvent.click(screen.getByRole("button"));

    expect(screen.getByRole("button").getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText("Поиск по блогу")).toBeDefined();
    expect(screen.getByText("Читаю статью")).toBeDefined();
  });

  it("показывает идущий шаг, не разворачивая остальных", () => {
    render(<ToolTrace tools={[tool("search_blog"), tool("read_article", "running")]} locale="ru" />);

    expect(screen.getByRole("button", { name: "Читаю статью" })).toBeDefined();
    expect(screen.queryByText("Поиск по блогу")).toBeNull();
  });
});
