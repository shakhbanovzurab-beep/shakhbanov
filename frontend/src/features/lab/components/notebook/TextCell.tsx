"use client";

/** Текстовая ячейка ноутбука: markdown на просмотре и поле правки. */

import { useEffect, useRef, useState } from "react";

import type { LabLabels } from "../../lib/labels";
import type { NotebookCell as Cell } from "../../lib/notebook-cells";
import { type CellActions, CellShell, CellTools } from "./CellChrome";
import { Markdown } from "./Markdown";

export function TextCell({
  cell,
  active,
  labels,
  actions,
}: {
  cell: Cell;
  active: boolean;
  labels: LabLabels;
  actions: CellActions;
}) {
  const [isEditing, setEditing] = useState(cell.source === "");
  const area = useRef<HTMLTextAreaElement>(null);

  // Переход к правке ставит каретку в конец текста: читатель дописывает
  // заметку заметно чаще, чем начинает её заново.
  useEffect(() => {
    if (!isEditing) return;
    const node = area.current;
    if (!node || cell.source === "") return;
    node.focus();
    node.setSelectionRange(node.value.length, node.value.length);
  }, [cell.source, isEditing]);

  return (
    <CellShell
      active={active}
      onFocus={actions.onFocus}
      gutter={
        <span
          aria-hidden
          className="mt-1 text-[10px] font-bold tracking-[0.08em] uppercase opacity-35"
        >
          md
        </span>
      }
      tools={<CellTools labels={labels} actions={actions} onEdit={() => setEditing(true)} />}
    >
      {isEditing ? (
        <textarea
          ref={area}
          value={cell.source}
          onChange={(event) => actions.onChange(event.target.value)}
          onBlur={() => setEditing(cell.source.trim() === "")}
          onKeyDown={(event) => {
            // Shift + Enter показывает размеченный текст — как в Colab.
            if (event.key === "Enter" && event.shiftKey) {
              event.preventDefault();
              if (cell.source.trim() !== "") setEditing(false);
              actions.onRunNext();
            }
            if (event.key === "Escape" && cell.source.trim() !== "") setEditing(false);
          }}
          rows={Math.max(2, cell.source.split("\n").length)}
          aria-label={labels.textPlaceholder}
          placeholder={labels.textPlaceholder}
          className="w-full resize-none bg-transparent px-2 py-1 text-[14.5px] leading-[1.6] outline-none"
        />
      ) : (
        // Двойной щелчок открывает правку — привычка из Colab; одиночный
        // оставлен выделению текста. Ролью кнопки этот блок не объявляется:
        // внутри заголовки, списки и таблицы, и для клавиатуры правку
        // открывает настоящая кнопка в панели ячейки.
        <div onDoubleClick={() => setEditing(true)} className="px-2 py-1">
          <Markdown source={cell.source} />
        </div>
      )}
    </CellShell>
  );
}
