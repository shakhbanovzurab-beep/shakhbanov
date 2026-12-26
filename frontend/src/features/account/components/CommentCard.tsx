"use client";

import Link from "next/link";

import type { Locale } from "@/shared/api/types";
import type { ModerationStatus, MyComment } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDateTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { SanitizedHtml } from "@/shared/ui/SanitizedHtml";

/**
 * Своя реплика в кабинете: материал, состояние модерации, правка и удаление.
 *
 * Какая реплика правится и где спрашивается подтверждение, решает вкладка:
 * правка одна на всю ленту, и состояние её живёт там.
 */
export function CommentCard({
  item,
  locale,
  statusLabel,
  editing,
  setEditing,
  draft,
  setDraft,
  confirming,
  setConfirming,
  save,
  remove,
}: {
  item: MyComment;
  locale: Locale;
  statusLabel: Record<ModerationStatus, string>;
  editing: string | null;
  setEditing: (id: string | null) => void;
  draft: string;
  setDraft: (draft: string) => void;
  confirming: string | null;
  setConfirming: (id: string | null) => void;
  save: (id: string) => Promise<void>;
  remove: (id: string) => Promise<void>;
}) {
  const t = getDictionary(locale);
  return (
    <li
      className="rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-5"
    >
      <div className="mb-2.5 flex flex-wrap items-baseline gap-2.5">
        {item.post_available && item.url ? (
          <Link
            href={localizedPath(item.url, locale)}
            className="text-[13.5px] font-bold text-[var(--color-accent-700)]"
          >
            {item.post_title ?? t.untitled}
          </Link>
        ) : (
          <span className="text-[13.5px] font-bold opacity-55">
            {item.post_title ?? t.untitled} · {t.cmtPostGone}
          </span>
        )}
        <span className="text-[12px] opacity-55">
          {formatDateTime(item.created_at, locale)}
        </span>
        <span className="flex-1" />
        <span
          className="rounded-full px-2.5 py-0.5 text-[12px] font-bold"
          style={{
            background:
              item.status === "approved"
                ? "var(--color-surface)"
                : "var(--color-accent-2-200)",
            color: item.status === "approved" ? "inherit" : "var(--color-accent-2-900)",
          }}
        >
          {statusLabel[item.status]}
        </span>
      </div>

      {editing === item.id ? (
        <div>
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            rows={4}
            aria-label={t.cmtEdit}
            className="w-full resize-y rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-surface)] px-4 py-3 text-[14.5px] outline-none focus:border-[var(--color-accent)]"
          />
          <div className="mt-2.5 flex gap-2.5">
            <button
              type="button"
              onClick={() => void save(item.id)}
              disabled={draft.trim().length === 0}
              className="lift rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-[14px] font-bold text-[var(--color-on-accent)] disabled:opacity-60"
            >
              {t.cmtSave}
            </button>
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="lift rounded-full border border-[var(--color-divider)] px-4 py-2.5 text-[14px] font-bold"
            >
              {t.cmtCancel}
            </button>
          </div>
        </div>
      ) : item.body_md ? (
        // Готовая разметка с сервера, как в обсуждении под статьёй: исходный
        // Markdown здесь показывал читателю «# Спасибо!» вместо заголовка.
        <SanitizedHtml html={item.body_html} className="cmt-text text-[14.5px]" />
      ) : (
        <p className="m-0 text-[14.5px] leading-[1.6] opacity-70">{t.cmtDeletedBody}</p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-3.5 text-[13px] opacity-70">
        <span>▲ {item.ups}</span>
        <span>▼ {item.downs}</span>
        <span>
          {t.cmtReplies}: {item.replies_count}
        </span>
        <span className="flex-1" />
        {item.can_edit && editing !== item.id ? (
          <button
            type="button"
            onClick={() => {
              setEditing(item.id);
              setDraft(item.body_md);
            }}
            className="font-bold hover:opacity-100"
          >
            {t.cmtEdit}
          </button>
        ) : null}
        {confirming === item.id ? (
          <>
            <span className="font-bold">{t.cmtRemoveConfirm}</span>
            <button
              type="button"
              onClick={() => void remove(item.id)}
              className="font-bold text-[var(--color-danger)]"
            >
              {t.yes}
            </button>
            <button type="button" onClick={() => setConfirming(null)} className="font-bold">
              {t.no}
            </button>
          </>
        ) : (
          <button
            type="button"
            onClick={() => setConfirming(item.id)}
            className="font-bold text-[var(--color-danger)]"
          >
            {t.cmtRemove}
          </button>
        )}
      </div>
    </li>
  );
}
