"use client";

import type { LeoTurn } from "@/features/leo/lib/leo-state";
import { isUserTurn } from "@/features/leo/lib/turn-text";
import type { Block } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

import { BlockStream } from "./blocks/BlockStream";
import { RichText } from "./blocks/RichText";
import { TurnActions } from "./TurnActions";

/** Реплики диалога: законченная и та, что ещё пишется. */

/**
 * Один ход переписки: сообщение или его правка.
 *
 * Вынесен из панели, потому что вся его сложность — местная: режим правки,
 * кнопки под ответом и раскладка по стороне. Панели от него нужен только
 * список.
 */
export function Turn({
  turn,
  locale,
  isFirst,
  editing,
  isRetrying,
  labels,
  onDraft,
  onCancelEdit,
  onStartEdit,
  onSubmitEdit,
  onRetry,
}: {
  turn: LeoTurn;
  locale: Locale;
  isFirst: boolean;
  /** Текст в поле правки; null — ход показывается как обычно. */
  editing: string | null;
  isRetrying: boolean;
  labels: { copy: string; copied: string; edit: string; retry: string; cancel: string; send: string };
  onDraft: (text: string) => void;
  onCancelEdit: () => void;
  onStartEdit: () => void;
  onSubmitEdit: (text: string) => void;
  onRetry: () => void;
}) {
  const isUser = isUserTurn(turn);

  return (
    <div
      className={`flex max-w-[88%] min-w-0 flex-col gap-2 ${isUser ? "self-end" : "self-start"}`}
    >
      {editing === null ? (
        <BlockStream blocks={turn.blocks} locale={locale} />
      ) : (
        <div className="flex min-w-[230px] flex-col gap-2.5 rounded-[16px_16px_5px_16px] bg-[var(--color-text)] px-[15px] py-3 text-[var(--color-bg)]">
          <textarea
            value={editing}
            onChange={(event) => onDraft(event.target.value)}
            rows={2}
            aria-label={labels.edit}
            className="w-full resize-y border-0 bg-transparent text-[15px] leading-[1.55] outline-none"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onCancelEdit}
              className="rounded-full px-[13px] py-1.5 text-[13px] font-bold opacity-74 hover:opacity-100"
            >
              {labels.cancel}
            </button>
            <button
              type="button"
              onClick={() => onSubmitEdit(editing)}
              className="rounded-full bg-[var(--color-accent)] px-3.5 py-1.5 text-[13px] font-bold text-[var(--color-on-accent)]"
            >
              {labels.send}
            </button>
          </div>
        </div>
      )}

      {editing === null && !isFirst ? (
        <TurnActions
          turn={turn}
          isUser={isUser}
          isRetrying={isRetrying}
          labels={{
            copy: labels.copy,
            copied: labels.copied,
            edit: labels.edit,
            retry: labels.retry,
          }}
          onEdit={onStartEdit}
          onRetry={onRetry}
        />
      ) : null}
    </div>
  );
}

/**
 * Ответ, пока он ещё пишется.
 *
 * Дописанная часть уже показывается блоками, а незаконченный хвост — текстом.
 * Строка состояния остаётся только до первого токена и на время работы
 * инструментов: иначе спиннер спорил бы с уже видимым ответом.
 */
export function LiveAnswer({
  isThinking,
  text,
  blocks,
  statusLabel,
  locale,
}: {
  isThinking: boolean;
  text: string;
  blocks: Block[];
  statusLabel: string;
  locale: Locale;
}) {
  if (!isThinking) return null;

  if (blocks.length > 0) {
    return (
      <div className="flex max-w-[88%] min-w-0 flex-col gap-2 self-start">
        <BlockStream blocks={blocks} locale={locale} />
      </div>
    );
  }

  if (text.trim()) {
    return (
      <div
        aria-live="polite"
        className="flex max-w-[88%] min-w-0 flex-col gap-2 self-start rounded-[16px_16px_16px_5px] bg-[var(--color-surface)] px-[15px] py-3 text-[15px] leading-[1.55] break-words"
      >
        <RichText text={text} />
      </div>
    );
  }

  return (
    <p
      role="status"
      className="flex items-center gap-[9px] self-start rounded-[16px_16px_16px_5px] bg-[var(--color-surface)] px-[15px] py-[11px] text-[13px] opacity-80"
    >
      <span
        aria-hidden
        className="size-3.5 animate-[spin_0.8s_linear_infinite] rounded-full border-2 border-[var(--color-divider)] border-t-[var(--color-accent)]"
      />
      {statusLabel}
    </p>
  );
}
