"use client";

import { useCallback, useState, type RefObject } from "react";

/**
 * Команды форматирования для поля с живым отображением.
 *
 * `execCommand` объявлен устаревшим, но замены для редактируемой области в
 * браузерах нет: ручная правка Range означала бы собственный движок редактора
 * ради полужирного в комментарии. Хук держит это решение в одном месте —
 * заменить его когда-нибудь придётся тоже в одном.
 *
 * `revision` растёт на каждое изменение: у редактируемой области нет
 * состояния, за которым React мог бы следить, а счётчику символов надо знать,
 * что текст поменялся.
 */
export function useEditorCommands(fieldRef: RefObject<HTMLDivElement | null>) {
  const [revision, setRevision] = useState(0);
  const touch = useCallback(() => setRevision((value) => value + 1), []);

  const command = useCallback(
    (name: string, value?: string) => {
      const field = fieldRef.current;
      if (!field) return;
      field.focus();
      const doc = field.ownerDocument;

      if (name === "block" && value) {
        applyBlock(doc, value);
      } else if (name === "link") {
        // Адрес приходит готовым из поля в пилюле: спрашивать его системным
        // окном значило бы выдёргивать человека со страницы.
        if (value) doc.execCommand("createLink", false, value);
      } else if (name === "formula") {
        // Формула остаётся текстом: KaTeX рисует её уже в опубликованном
        // комментарии, а в поле человеку нужен исходник, чтобы его править.
        const selected = doc.getSelection()?.toString() ?? "";
        doc.execCommand("insertText", false, `$${selected}$`);
      } else {
        doc.execCommand(name);
      }
      touch();
    },
    [fieldRef, touch],
  );

  return { command, revision, touch };
}

/** Заголовок, список или обычный абзац на месте текущей строки. */
function applyBlock(doc: Document, tag: string): void {
  if (tag === "OL") doc.execCommand("insertOrderedList");
  else if (tag === "UL") doc.execCommand("insertUnorderedList");
  else doc.execCommand("formatBlock", false, tag);
}
