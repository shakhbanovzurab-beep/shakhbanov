import type { TableBlock } from "@/features/leo/types";

import { InlineMarkdown } from "./InlineMarkdown";

/**
 * Результат SQL-запроса. Моноширинный шрифт, первая строка — заголовки.
 *
 * Ячейки проходят через разбор разметки: в сравнительной таблице половина
 * содержимого — обозначения вроде `$P(D)$`, и сырой TeX в ней читается не
 * лучше, чем в тексте. Числа остаются числами: разбирать в них нечего.
 */
export function TableBlockView({ block }: { block: TableBlock }) {
  return (
    <figure className="overflow-hidden rounded-[16px] border border-[var(--color-divider)]">
      {block.note ? (
        <figcaption className="border-b border-[var(--color-divider)] bg-[var(--color-surface)] px-3 py-[9px] text-[11px] tracking-[0.1em] uppercase opacity-74">
          {block.note}
        </figcaption>
      ) : null}
      <div className="overflow-x-auto">
        <table className="w-full font-mono text-[12.5px]">
          <thead>
            <tr>
              {block.columns.map((column) => (
                <th
                  key={column}
                  className="border-b border-[var(--color-divider)] px-3 py-[9px] text-left font-bold opacity-70"
                >
                  <InlineMarkdown text={column} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, rowIndex) => (
              <tr key={`${rowIndex}-${String(row[0])}`}>
                {row.map((cell, cellIndex) => (
                  <td
                    key={`${block.columns[cellIndex] ?? cellIndex}`}
                    className="border-b border-[var(--color-divider)] px-3 py-[9px]"
                  >
                    {typeof cell === "string" ? <InlineMarkdown text={cell} /> : (cell ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
