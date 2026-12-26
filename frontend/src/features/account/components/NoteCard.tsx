"use client";

import Link from "next/link";

import type { Locale } from "@/shared/api/types";
import type { Note } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";

/** Длина приписки к заметке: тот же предел, что `MAX_COMMENT_CHARS` на сервере. */
const COMMENT_MAX = 1000;

/**
 * Заметка в кабинете: фрагмент, приписка, источник и действия.
 *
 * Выбор, правка приписки и её черновик живут во вкладке: правка одна на весь
 * список, а выбранные удаляются одним запросом.
 */
export function NoteCard({
  note,
  locale,
  selected,
  toggle,
  editing,
  setEditing,
  draft,
  setDraft,
  saveComment,
  removeOne,
}: {
  note: Note;
  locale: Locale;
  selected: Set<string>;
  toggle: (id: string) => void;
  editing: string | null;
  setEditing: (id: string | null) => void;
  draft: string;
  setDraft: (draft: string) => void;
  saveComment: (id: string) => Promise<void>;
  removeOne: (id: string) => Promise<void>;
}) {
  const t = getDictionary(locale);
  return (
    <article
      className="flex flex-col gap-3 rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-5"
      style={selected.has(note.id) ? { borderColor: "var(--color-accent)" } : undefined}
    >
      <label className="flex items-start gap-2.5">
        <input
          type="checkbox"
          checked={selected.has(note.id)}
          onChange={() => toggle(note.id)}
          aria-label={t.select}
          className="mt-1 size-4 flex-none accent-[var(--color-accent)]"
        />
        <span className="m-0 border-l-2 border-[var(--color-accent)] pl-3.5 text-[14.5px] leading-[1.6]">
          {note.text}
        </span>
      </label>

      {editing === note.id ? (
        <div>
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            rows={2}
            maxLength={COMMENT_MAX}
            aria-label={t.noteComment}
            placeholder={t.noteCommentPlaceholder}
            className="w-full resize-y rounded-[16px] border border-[var(--color-divider)] bg-[var(--color-surface)] px-3.5 py-2.5 text-[14px] outline-none focus:border-[var(--color-accent)]"
          />
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={() => void saveComment(note.id)}
              className="lift rounded-full bg-[var(--color-accent)] px-4 py-2 text-[13px] font-bold text-[var(--color-on-accent)]"
            >
              {t.saveBtn}
            </button>
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="lift rounded-full border border-[var(--color-divider)] px-3.5 py-2 text-[13px] font-bold"
            >
              {t.cancel}
            </button>
          </div>
        </div>
      ) : note.comment ? (
        <p className="m-0 text-[13.5px] leading-[1.55] opacity-80">{note.comment}</p>
      ) : null}

      <div className="flex flex-wrap items-center gap-2.5">
        {note.post_available && note.url ? (
          <Link
            href={localizedPath(note.url, locale)}
            className="min-w-0 flex-1 truncate text-[13px] font-bold text-[var(--color-accent-700)]"
          >
            {note.post_title ?? t.untitled}
          </Link>
        ) : (
          <span className="min-w-0 flex-1 truncate text-[13px] font-bold opacity-55">
            {note.post_title ?? t.untitled} · {t.notePostGone}
          </span>
        )}
        <span className="text-[12px] whitespace-nowrap opacity-55">
          {formatDate(note.created_at, locale)}
        </span>
      </div>

      <div className="flex flex-wrap gap-3.5">
        {editing === note.id ? null : (
          <button
            type="button"
            onClick={() => {
              setEditing(note.id);
              setDraft(note.comment ?? "");
            }}
            className="text-[13px] font-bold opacity-70 hover:opacity-100"
          >
            {note.comment ? t.noteEditComment : t.noteAddComment}
          </button>
        )}
        <button
          type="button"
          onClick={() => void removeOne(note.id)}
          className="text-[13px] font-bold text-[var(--color-danger)] opacity-80 hover:opacity-100"
        >
          {t.delete}
        </button>
      </div>
    </article>
  );
}
