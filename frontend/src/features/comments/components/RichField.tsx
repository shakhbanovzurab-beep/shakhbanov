"use client";

import { useCallback, useEffect, type RefObject } from "react";

import { countComment } from "@/shared/lib/userText";

import { toMarkdown } from "../lib/markdown";
import { MAX_COMMENT_CHARS } from "../useCommentSubmit";

/**
 * Поле ввода комментария с живым форматированием.
 *
 * Полужирный виден полужирным прямо во время набора, ссылка — ссылкой. Из-за
 * этого поле не `textarea`, а редактируемая область: `textarea` показывает
 * только простой текст и звёздочки разметки читателю пришлось бы держать в
 * голове.
 *
 * Наружу оно отдаёт Markdown — его собирает `toMarkdown` перед отправкой, и
 * именно он уходит в модерацию и в базу. Сырой HTML отсюда никуда не идёт.
 *
 * На пределе длины поле перестаёт принимать текст. Раньше лимит проверялся
 * только при отправке: человек дописывал абзац и узнавал о переборе, когда
 * жал кнопку, — и сам решал, что вычёркивать. Теперь предел виден сразу.
 */
type RichFieldProps = {
  fieldRef: RefObject<HTMLDivElement | null>;
  placeholder: string;
  /** Вызывается на любое изменение содержимого. */
  onInput: () => void;
};

export function RichField({ fieldRef, placeholder, onInput }: RichFieldProps) {
  // Вставка — только текстом. Чужая вёрстка из буфера принесла бы в поле
  // элементы, которых редактор не создаёт и не умеет переводить в Markdown,
  // а заодно и чужие стили.
  const paste = useCallback((event: React.ClipboardEvent<HTMLDivElement>) => {
    event.preventDefault();
    const field = event.currentTarget;
    // Вставка проходит мимо посимвольного ввода, поэтому лишнее отрезается
    // здесь: иначе один Ctrl+V перепрыгнул бы предел целым абзацем.
    const room = MAX_COMMENT_CHARS - countComment(toMarkdown(field));
    if (room <= 0) return;
    const text = event.clipboardData.getData("text/plain").slice(0, room);
    field.ownerDocument.execCommand("insertText", false, text);
  }, []);

  // Предел держится на beforeinput, а не на onInput: отменить ввод можно
  // только до того, как символ попал в поле. Удаление и отмену пропускаем —
  // они длину уменьшают, и запрещать их на пределе значило бы запереть текст.
  useEffect(() => {
    const field = fieldRef.current;
    if (!field) return;

    const guard = (event: InputEvent) => {
      if (!event.inputType.startsWith("insert")) return;
      if (countComment(toMarkdown(field)) < MAX_COMMENT_CHARS) return;
      event.preventDefault();
    };

    field.addEventListener("beforeinput", guard);
    return () => field.removeEventListener("beforeinput", guard);
  }, [fieldRef]);

  return (
    <div
      ref={fieldRef}
      contentEditable
      suppressContentEditableWarning
      role="textbox"
      aria-multiline="true"
      aria-label={placeholder}
      data-placeholder={placeholder}
      onInput={onInput}
      onPaste={paste}
      className="rich-field min-w-0 flex-1 py-[7px] text-[16px] leading-[1.55] outline-none"
    />
  );
}
