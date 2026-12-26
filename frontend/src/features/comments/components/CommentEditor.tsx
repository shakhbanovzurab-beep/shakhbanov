"use client";

import { useEffect, useRef } from "react";

import { sanitizeUserHtml } from "@/shared/lib/sanitize";

import { toMarkdown } from "../lib/markdown";
import { useEditorCommands } from "../useEditorCommands";

import type { CommentLabels } from "./comment-labels";
import { CommentCounter } from "./CommentCounter";
import { FormatPill } from "./FormatPill";
import { RichField } from "./RichField";

/**
 * Правка опубликованного комментария на месте.
 *
 * Поле то же самое, что и у нового комментария: живое форматирование,
 * пилюля по выделению. Открывается уже разобранным текстом — читатель правит
 * то, что видит, а не разметку.
 */
export function CommentEditor({
  html,
  labels,
  isPending,
  error,
  onCancel,
  onSave,
}: {
  html: string;
  labels: CommentLabels;
  isPending: boolean;
  error: string | null;
  onCancel: () => void;
  onSave: (body: string) => void;
}) {
  const fieldRef = useRef<HTMLDivElement>(null);
  const { command, revision, touch } = useEditorCommands(fieldRef);

  // Существующий текст кладётся в поле один раз, при открытии правки: дальше
  // содержимым владеет сам браузер, и переписывать его на каждый рендер
  // значило бы сбрасывать курсор в начало на каждом нажатии клавиши.
  useEffect(() => {
    const field = fieldRef.current;
    // Тот же очиститель, что и при показе: в редактор попадает ровно то, что
    // читатель видел, без чего-либо ещё.
    if (field) field.innerHTML = sanitizeUserHtml(html);
    // html в зависимостях не нужен: правка открыта — источник истины поле.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="mb-3">
      <FormatPill fieldRef={fieldRef} onCommand={command} labels={labels} />
      <div className="rounded-[18px] border border-[var(--color-divider)] px-3.5 py-2">
        <RichField fieldRef={fieldRef} placeholder={labels.edit} onInput={touch} />
      </div>

      {/* Счётчик стоит в ряду кнопок, как и в форме нового комментария: одна
          и та же вещь не должна жить в двух разных местах. */}
      <div className="mt-2 flex items-center gap-2">
        <CommentCounter fieldRef={fieldRef} revision={revision} label={labels.charsLeft} />
        <button
          type="button"
          disabled={isPending}
          onClick={() => {
            const field = fieldRef.current;
            if (field) onSave(toMarkdown(field));
          }}
          className="lift rounded-full bg-[var(--color-accent)] px-4 py-1.5 text-[13px] font-bold text-[var(--color-on-accent)] disabled:opacity-50"
        >
          {labels.save}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-full px-3 py-1.5 text-[13px] font-semibold opacity-70 hover:opacity-100"
        >
          {labels.cancel}
        </button>
        {error !== null ? (
          <span role="alert" className="text-[13px] text-[var(--color-accent)]">
            {error}
          </span>
        ) : null}
      </div>
    </div>
  );
}
