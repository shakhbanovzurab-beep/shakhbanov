"use client";

import type { ReactNode } from "react";

import type { Comment } from "@/shared/api/activity-types";

import type { CommentLabels } from "./comment-labels";

const MAX_DEPTH = 4;

/**
 * Вопрос об удалении: он занимает весь ряд действий вместо кнопок.
 *
 * Состояние вопроса живёт в ветке — здесь только ответ на него.
 */
export function RemoveConfirm({
  labels,
  isPending,
  remove,
  setConfirmingRemove,
}: {
  labels: CommentLabels;
  isPending: boolean;
  remove: () => void;
  setConfirmingRemove: (confirming: boolean) => void;
}) {
  return (
    <>
      <span className="pr-1 text-[14px] opacity-74">{labels.removeConfirm}</span>
      <button
        type="button"
        disabled={isPending}
        onClick={remove}
        className="lift rounded-full bg-[var(--color-accent)] px-[13px] py-1.5 text-[14px] font-bold text-[var(--color-on-accent)] disabled:opacity-50"
      >
        {labels.remove}
      </button>
      <button
        type="button"
        onClick={() => setConfirmingRemove(false)}
        className="lift rounded-full px-[13px] py-1.5 text-[14px] font-semibold opacity-64 hover:bg-[var(--color-surface)] hover:opacity-100"
      >
        {labels.cancel}
      </button>
    </>
  );
}

/**
 * Ряд действий под репликой: голоса, ответ, правка и удаление.
 *
 * Стрелки приходят готовым узлом, а состояние правки и вопроса об удалении
 * живёт в ветке — ряд только показывает кнопки и зовёт её.
 */
export function CommentActions({
  comment,
  labels,
  votes,
  hasFailed,
  isEditing,
  setEditing,
  setConfirmingRemove,
  onReply,
}: {
  comment: Comment;
  labels: CommentLabels;
  votes: ReactNode;
  hasFailed: boolean;
  isEditing: boolean;
  setEditing: (editing: boolean) => void;
  setConfirmingRemove: (confirming: boolean) => void;
  onReply: (parentId: string) => void;
}) {
  return (
    <>
      {votes}
      {comment.depth < MAX_DEPTH ? (
        <button
          type="button"
          onClick={() => onReply(comment.id)}
          className="lift rounded-full px-[13px] py-1.5 text-[14px] font-semibold opacity-74 hover:bg-[var(--color-surface)] hover:opacity-100"
        >
          {labels.reply}
        </button>
      ) : null}
      {/* Править можно, пока открыто окно правки, — иначе под уже
          отвеченной репликой появился бы другой текст. Удалить своё
          автор вправе когда угодно, поэтому кнопки разведены по
          разным признакам. */}
      {comment.can_edit && !isEditing ? (
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="lift rounded-full px-[13px] py-1.5 text-[14px] font-semibold opacity-64 hover:bg-[var(--color-surface)] hover:opacity-100"
        >
          {labels.edit}
        </button>
      ) : null}
      {comment.is_mine && !isEditing ? (
        <button
          type="button"
          onClick={() => setConfirmingRemove(true)}
          className="lift rounded-full px-[13px] py-1.5 text-[14px] font-semibold opacity-64 hover:bg-[var(--color-surface)] hover:opacity-100"
        >
          {labels.remove}
        </button>
      ) : null}
      {hasFailed ? (
        <span role="status" className="text-[13px] text-[var(--color-accent)]">
          {labels.voteFailed}
        </span>
      ) : null}
    </>
  );
}
