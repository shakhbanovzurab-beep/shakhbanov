"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { api, errorMessage } from "@/shared/api/browser";
import { useToast } from "@/shared/ui/Toaster";

type Selection = { text: string; x: number; y: number };

const MIN_SELECTION_LENGTH = 3;
const MAX_NOTE_LENGTH = 2000;
const DEBOUNCE_MS = 220;
/** Зазор между низом выделения и меню. */
const GAP = 10;
/** Отступ от нижнего края окна, ниже которого меню не опускается. */
const VIEWPORT_GAP = 12;
const ONE_ITEM_HEIGHT = 46;
const TWO_ITEMS_HEIGHT = 88;

type SelectionMenuProps = {
  postId: string;
  saveLabel: string;
  askLabel: string;
  /** Что сказать читателю после сохранения: успех, дубль, отказ. */
  labels: { saved: string; duplicate: string; failed: string };
  /** Заметки живут в кабинете, поэтому гостю пункт сохранения не показываем. */
  canSaveNote: boolean;
  onAskLeo: (fragment: string) => void;
};

/** Пункт меню: строка с иконкой на тёмной подложке. */
const ITEM_CLASS =
  "flex items-center gap-2.5 rounded-[10px] px-3.5 py-2 text-[13.5px] font-semibold whitespace-nowrap transition-colors duration-[180ms] hover:bg-[color-mix(in_srgb,var(--color-bg)_16%,transparent)]";

/** Где выделение принадлежит не статье, а редактору. */
const EDITABLE = '[contenteditable="true"], input, textarea';

/**
 * Лежит ли выделение внутри поля ввода.
 *
 * Меню — про чтение статьи: выделяя слово в своём же комментарии, человек
 * собирается его отформатировать, а не спросить о нём Leo. Там всплывает
 * пилюля редактора, и второе меню поверх неё только мешает.
 */
function isEditable(node: Node | null): boolean {
  const element = node instanceof HTMLElement ? node : node?.parentElement;
  return element?.closest(EDITABLE) != null;
}

/**
 * Всплывающее меню под выделенным фрагментом статьи.
 *
 * Событие selectionchange приходит на каждое движение курсора, поэтому
 * обработка отложена: иначе меню дёргалось бы при протягивании выделения.
 *
 * Рисуется порталом в body: у .app стоит container-type, а он делает элемент
 * содержащим блоком для position:fixed — внутри статьи меню отсчитывало бы
 * координаты от .app и уезжало вниз на высоту шапки.
 */
export function SelectionMenu({
  postId,
  saveLabel,
  askLabel,
  labels,
  canSaveNote,
  onAskLeo,
}: SelectionMenuProps) {
  const notify = useToast();
  const [selection, setSelection] = useState<Selection | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const read = () => {
      const active = window.getSelection();
      const text = active ? String(active).trim() : "";
      if (
        !text ||
        text.length < MIN_SELECTION_LENGTH ||
        active?.rangeCount === 0 ||
        isEditable(active?.anchorNode ?? null)
      ) {
        setSelection(null);
        return;
      }
      const rect = active!.getRangeAt(0).getBoundingClientRect();
      if (!rect.width && !rect.height) return;
      const height = canSaveNote ? TWO_ITEMS_HEIGHT : ONE_ITEM_HEIGHT;
      setSelection({
        text,
        x: rect.left + rect.width / 2,
        y: Math.min(window.innerHeight - height - VIEWPORT_GAP, rect.bottom + GAP),
      });
    };

    const onSelectionChange = () => {
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(read, DEBOUNCE_MS);
    };

    document.addEventListener("selectionchange", onSelectionChange);
    return () => {
      document.removeEventListener("selectionchange", onSelectionChange);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [canSaveNote]);

  const dismiss = useCallback(() => {
    window.getSelection()?.removeAllRanges();
    setSelection(null);
  }, []);

  const saveNote = useCallback(async () => {
    if (!selection) return;
    const text = selection.text.slice(0, MAX_NOTE_LENGTH);
    dismiss();
    // Ответ обязателен. Прежде запрос отправлялся и забывался: читатель
    // выделял фрагмент, нажимал «сохранить» и не узнавал ничего — ни что
    // сохранилось, ни что не вошёл, ни что этот фрагмент у него уже есть.
    try {
      const created = await api<{ id: string; duplicate: boolean }>("/notes/", {
        method: "POST",
        body: { post_id: postId, text },
      });
      notify(created.duplicate ? labels.duplicate : labels.saved);
    } catch (error) {
      notify(errorMessage(error, labels.failed), "error");
    }
  }, [selection, postId, dismiss, notify, labels]);

  const askLeo = useCallback(() => {
    if (!selection) return;
    const fragment = selection.text.slice(0, 180);
    dismiss();
    onAskLeo(fragment);
  }, [selection, dismiss, onAskLeo]);

  if (!selection) return null;

  return createPortal(
    <div
      role="toolbar"
      aria-label={askLabel}
      style={{ left: selection.x, top: selection.y }}
      className="fixed z-[92] flex -translate-x-1/2 animate-[sel-pop_0.22s_cubic-bezier(.2,.7,.3,1)_both] flex-col rounded-[14px] bg-[var(--color-text)] p-[5px] text-[var(--color-bg)] shadow-[var(--shadow-lg)]"
    >
      <button type="button" onClick={askLeo} className={ITEM_CLASS}>
        <span
          aria-hidden
          className="grid size-[17px] flex-none place-items-center rounded-md bg-[var(--color-accent)]"
        >
          <span className="flex gap-[3px]">
            <span className="block h-1.5 w-0.5 rounded-full bg-white" />
            <span className="block h-1.5 w-0.5 rounded-full bg-white" />
          </span>
        </span>
        {askLabel}
      </button>

      {canSaveNote ? (
        <button type="button" onClick={saveNote} className={ITEM_CLASS}>
          <svg
            aria-hidden
            width="17"
            height="17"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="flex-none"
          >
            <path d="M6.5 4.5h11a1.5 1.5 0 0 1 1.5 1.5v13.2a.9.9 0 0 1-1.4.75L12 16.2l-5.6 3.75A.9.9 0 0 1 5 19.2V6a1.5 1.5 0 0 1 1.5-1.5z" />
          </svg>
          {saveLabel}
        </button>
      ) : null}
    </div>,
    document.body,
  );
}
