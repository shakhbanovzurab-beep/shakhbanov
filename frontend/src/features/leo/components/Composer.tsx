"use client";

import type { RefObject } from "react";

import { resizeDraft } from "@/features/leo/lib/draft";

/** Поле вопроса с прикреплённым фрагментом статьи. */

/** Поле ввода вопроса и кнопка отправки. */
export function Composer({
  fieldRef,
  draft,
  attachment,
  isBusy,
  onDraft,
  onSend,
  onStop,
  onDetach,
  labels,
}: {
  fieldRef: RefObject<HTMLTextAreaElement | null>;
  draft: string;
  attachment: string | null;
  isBusy: boolean;
  onDraft: (text: string) => void;
  onSend: () => void;
  onStop: () => void;
  onDetach: () => void;
  labels: {
    placeholder: string;
    send: string;
    stop: string;
    fragment: string;
    fragmentPlaceholder: string;
    dropFragment: string;
  };
}) {
  // Пустое поле при прикреплённом фрагменте — не пустой вопрос: отправлять
  // есть что, и подсказка ниже говорит, чем вопрос станет.
  const isEmpty = draft.trim().length === 0 && attachment === null;
  const placeholder = attachment ? labels.fragmentPlaceholder : labels.placeholder;

  return (
    <form
      className="flex flex-col gap-2 border-t border-[var(--color-divider)] px-3.5 py-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      {attachment ? (
        <Attachment
          fragment={attachment}
          onDrop={onDetach}
          labels={{ label: labels.fragment, drop: labels.dropFragment }}
        />
      ) : null}
      <div className="flex items-end gap-2.5">
      <textarea
        ref={fieldRef}
        value={draft}
        rows={1}
        onChange={(event) => {
          onDraft(event.target.value);
          resizeDraft(event.target);
        }}
        onKeyDown={(event) => {
          // Enter отправляет, Shift+Enter переносит строку. isComposing —
          // ввод иероглифов и диакритики: там Enter подтверждает подсказку.
          if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
          event.preventDefault();
          onSend();
        }}
        placeholder={placeholder}
        aria-label={placeholder}
        className="max-h-[132px] min-w-0 flex-1 resize-none border-0 bg-transparent py-1 text-[15px] leading-[1.5] outline-none"
      />
      {/* Пока агент работает, отправлять нечего, а остановить — есть что.
          Одна кнопка на два состояния, как у ячейки в лаборатории: читателю
          не приходится искать «Стоп» отдельно от того места, куда он только
          что нажал «Отправить». */}
      {isBusy ? (
        <button
          type="button"
          onClick={onStop}
          aria-label={labels.stop}
          className="grid size-[34px] flex-none place-items-center rounded-[11px] bg-[var(--color-text)] text-[var(--color-bg)] transition-[filter] hover:brightness-125"
        >
          <span aria-hidden className="size-[11px] rounded-[2px] bg-current" />
        </button>
      ) : (
        <button
          type="submit"
          disabled={isEmpty}
          aria-label={labels.send}
          className="grid size-[34px] flex-none place-items-center rounded-[11px] bg-[var(--color-accent)] text-[15px] text-[var(--color-on-accent)] transition-[filter] hover:brightness-95 disabled:opacity-40"
        >
          <span aria-hidden>↑</span>
        </button>
      )}
      </div>
    </form>
  );
}

/**
 * Прикреплённый фрагмент статьи над полем ввода.
 *
 * Показывается целиком в три строки и обрезается многоточием: читателю нужно
 * узнать выделенное, а не перечитать его. Полный текст уедет с вопросом.
 */
function Attachment({
  fragment,
  onDrop,
  labels,
}: {
  fragment: string;
  onDrop: () => void;
  labels: { label: string; drop: string };
}) {
  return (
    <div className="flex items-start gap-2 rounded-[12px] border-l-2 border-[var(--color-accent)] bg-[var(--color-surface)] py-2 pr-2 pl-3">
      <div className="min-w-0 flex-1">
        <p className="text-[10px] tracking-[0.16em] uppercase opacity-55">{labels.label}</p>
        <p className="mt-1 line-clamp-3 text-[13px] leading-[1.45] opacity-80">{fragment}</p>
      </div>
      <button
        type="button"
        onClick={onDrop}
        aria-label={labels.drop}
        title={labels.drop}
        className="grid size-[22px] flex-none place-items-center rounded-full text-[15px] leading-none opacity-55 transition-opacity hover:opacity-100"
      >
        <span aria-hidden>×</span>
      </button>
    </div>
  );
}
