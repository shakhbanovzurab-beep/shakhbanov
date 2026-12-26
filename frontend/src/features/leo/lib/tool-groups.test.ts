import { describe, expect, it } from "vitest";

import { groupIdentity, groupTools } from "@/features/leo/lib/tool-groups";
import { toolLabel } from "@/features/leo/lib/tool-labels";
import type { Block, ToolBlock } from "@/features/leo/types";

/**
 * След инструментов свёрнут, а ответ виден сразу.
 *
 * Проверяется договор, на котором стоит свёрнутый «Ход работы»: соседние шаги
 * собираются в одну группу, а текст между ними группу разрывает — иначе
 * свёрнутым оказался бы и рассказ, который агент вёл по ходу дела.
 */

function tool(name: string): ToolBlock {
  return { type: "tool", tool: name, note: null, status: "ok" };
}

const answer: Block = { type: "text", role: "assistant", text: "Ответ." };

describe("группировка следа", () => {
  it("собирает соседние шаги в одну группу", () => {
    const groups = groupTools([tool("search_blog"), tool("read_article"), answer]);

    expect(groups).toHaveLength(2);
    expect(groups[0]).toEqual({
      kind: "tools",
      tools: [tool("search_blog"), tool("read_article")],
    });
    expect(groups[1]).toEqual({ kind: "single", block: answer });
  });

  it("разрывает группу текстом между шагами", () => {
    const groups = groupTools([tool("search_blog"), answer, tool("read_article")]);

    expect(groups.map((group) => group.kind)).toEqual(["tools", "single", "tools"]);
  });

  it("не трогает ход без инструментов", () => {
    expect(groupTools([answer])).toEqual([{ kind: "single", block: answer }]);
  });

  it("разводит группы по содержимому: ключ считается по именам шагов", () => {
    const [first, second] = groupTools([tool("search_blog"), answer, tool("read_article")]);

    expect(groupIdentity(first)).toBe("tools:search_blog");
    expect(groupIdentity(second)).toBe("text");
  });
});

describe("названия инструментов", () => {
  it("показывает читателю действие, а не имя функции", () => {
    expect(toolLabel("search_blog", "ru")).toBe("Поиск по блогу");
    expect(toolLabel("read_article", "ru")).toBe("Читаю статью");
    expect(toolLabel("search_blog", "en")).toBe("Searching the blog");
  });

  it("молчит о непереведённом инструменте, чтобы он остался виден как есть", () => {
    expect(toolLabel("unknown", "ru")).toBeNull();
  });
});
