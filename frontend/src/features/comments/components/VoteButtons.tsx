"use client";

import Link from "next/link";

import type { CommentLabels } from "./comment-labels";

const UP_CLASSES =
  "lift flex items-center gap-[7px] rounded-full px-[13px] py-1.5 text-[14px] font-bold hover:bg-[var(--color-accent-200)]";
const DOWN_CLASSES =
  "lift rounded-full px-[11px] py-1.5 text-[14px] hover:bg-[var(--color-surface)]";

/**
 * Стрелки с двумя счётчиками.
 *
 * Гостю они ведут на вход, а не молча ничего не делают: кнопка, которая
 * выглядит нажимаемой и не реагирует, читается как поломка. Счётчик минусов
 * показывается только когда он не нулевой — пустой ноль под каждым
 * комментарием превращает обсуждение в табло.
 */
export function VoteButtons({
  tally,
  labels,
  isAuthenticated,
  loginHref,
  onVote,
}: {
  tally: { ups: number; downs: number; myVote: number };
  labels: CommentLabels;
  isAuthenticated: boolean;
  loginHref: string;
  onVote: (value: number) => void;
}) {
  const downs = tally.downs > 0 ? <span className="ml-1.5">{tally.downs}</span> : null;

  if (!isAuthenticated) {
    return (
      <>
        <Link
          href={loginHref}
          title={labels.voteGuest}
          aria-label={`${labels.up} — ${labels.voteGuest}`}
          className={UP_CLASSES}
          style={{ background: "var(--color-surface)" }}
        >
          <span aria-hidden>▲</span>
          <span>{tally.ups}</span>
        </Link>
        <Link
          href={loginHref}
          title={labels.voteGuest}
          aria-label={`${labels.down} — ${labels.voteGuest}`}
          className={DOWN_CLASSES}
          style={{ opacity: 0.5 }}
        >
          <span aria-hidden>▼</span>
          {downs}
        </Link>
      </>
    );
  }

  return (
    <>
      <button
        type="button"
        onClick={() => onVote(1)}
        aria-pressed={tally.myVote > 0}
        aria-label={labels.up}
        className={UP_CLASSES}
        style={{ background: tally.myVote > 0 ? "var(--color-accent-200)" : "var(--color-surface)" }}
      >
        <span aria-hidden>▲</span>
        <span>{tally.ups}</span>
      </button>
      <button
        type="button"
        onClick={() => onVote(-1)}
        aria-pressed={tally.myVote < 0}
        aria-label={labels.down}
        className={DOWN_CLASSES}
        style={{ opacity: tally.myVote < 0 ? 1 : 0.5 }}
      >
        <span aria-hidden>▼</span>
        {downs}
      </button>
    </>
  );
}
