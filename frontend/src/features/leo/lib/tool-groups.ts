/**
 * Группировка следа инструментов.
 *
 * Подряд идущие шаги агента сворачиваются в одну строку: читателю нужен
 * ответ, а не протокол вызовов. Группировка идёт по соседству, а не по всему
 * ходу: если между шагами вклинился текст, это уже другая часть рассказа, и
 * сворачивать её вместе с предыдущей нельзя.
 */

import type { Block, ToolBlock } from "@/features/leo/types";

export type BlockGroup =
  | { kind: "tools"; tools: ToolBlock[] }
  | { kind: "single"; block: Block };

/** Раскладывает блоки хода, собирая соседние следы инструментов вместе. */
export function groupTools(blocks: readonly Block[]): BlockGroup[] {
  const groups: BlockGroup[] = [];

  for (const block of blocks) {
    if (block.type !== "tool") {
      groups.push({ kind: "single", block });
      continue;
    }
    const last = groups.at(-1);
    if (last?.kind === "tools") {
      last.tools.push(block);
    } else {
      groups.push({ kind: "tools", tools: [block] });
    }
  }

  return groups;
}

/** Опознание группы для ключа списка: по содержимому, а не по позиции. */
export function groupIdentity(group: BlockGroup): string {
  return group.kind === "tools"
    ? `tools:${group.tools.map((tool) => tool.tool).join(",")}`
    : group.block.type;
}
