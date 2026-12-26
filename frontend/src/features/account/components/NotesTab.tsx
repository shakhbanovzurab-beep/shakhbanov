"use client";

import { useCallback, useEffect, useState } from "react";

import { deleteNotes, fetchNotes, updateNote } from "@/features/account/api/client";
import { useCursorList } from "@/features/account/lib/useCursorList";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { Note } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { EmptyState, ErrorState, ListSkeleton, LoadMore } from "@/shared/ui/States";
import { useToast } from "@/shared/ui/Toaster";

import { NoteCard } from "./NoteCard";

/** Пауза перед запросом поиска: набор идёт быстрее, чем отвечает сеть. */
const SEARCH_DEBOUNCE_MS = 300;

/**
 * Заметки: сохранённые фрагменты статей.
 *
 * Прежде вкладка запрашивала `/notes/?limit=50` и ожидала массив, а получала
 * страницу с полем `items`: `notes.length` было `undefined`, `notes.map` —
 * исключением. Вкладка не работала вовсе.
 *
 * Что здесь появилось сверх починки: поиск по своим заметкам, приписка к
 * фрагменту, выбор нескольких и удаление пачкой, курсорная подгрузка и
 * честное состояние материала — снятый с публикации источник помечается, а не
 * притворяется живой ссылкой на 404.
 */
export function NotesTab({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [query, setQuery] = useState("");
  const [applied, setApplied] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  // Ввод и запрос разведены: сеть не должна дёргаться на каждую букву.
  useEffect(() => {
    const timer = window.setTimeout(() => setApplied(query.trim()), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [query]);

  const load = useCallback(
    (cursor: string | null, signal: AbortSignal) => fetchNotes({ cursor, q: applied }, signal),
    [applied],
  );
  const list = useCursorList<Note>(applied, load, t.loadFailed);

  const toggle = useCallback((id: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const removeSelected = useCallback(async () => {
    const ids = [...selected];
    if (ids.length === 0) return;
    list.replace((items) => items.filter((row) => !selected.has(row.id)));
    setSelected(new Set());
    try {
      await deleteNotes(ids);
      notify(t.notesDeleted);
    } catch (caught) {
      list.reload();
      notify(errorMessage(caught, t.actionFailed), "error");
    }
  }, [list, notify, selected, t.actionFailed, t.notesDeleted]);

  const removeOne = useCallback(
    async (id: string) => {
      list.replace((items) => items.filter((row) => row.id !== id));
      try {
        await deleteNotes([id]);
        notify(t.notesDeleted);
      } catch (caught) {
        list.reload();
        notify(errorMessage(caught, t.actionFailed), "error");
      }
    },
    [list, notify, t.actionFailed, t.notesDeleted],
  );

  const saveComment = useCallback(
    async (id: string) => {
      const text = draft.trim();
      try {
        const updated = await updateNote(id, text || null);
        list.replace((items) => items.map((row) => (row.id === id ? updated : row)));
        setEditing(null);
        notify(t.saved);
      } catch (caught) {
        notify(errorMessage(caught, t.actionFailed), "error");
      }
    },
    [draft, list, notify, t.actionFailed, t.saved],
  );

  return (
    <>
      <div className="mb-[18px] flex flex-wrap items-baseline gap-3.5">
        <h2 className="m-0 text-[26px] tracking-[-0.03em]">{t.notes}</h2>
        <span className="flex-1" />
        <label className="block">
          <span className="sr-only">{t.searchNotes}</span>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            type="search"
            placeholder={t.searchNotes}
            maxLength={120}
            className="w-[220px] max-w-full rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-2 text-[14px] outline-none focus:border-[var(--color-accent)]"
          />
        </label>
      </div>

      <p className="mb-3.5 text-[13px] opacity-60">{t.notesHint}</p>

      {selected.size > 0 ? (
        <div className="mb-3.5 flex flex-wrap items-center gap-3">
          <span className="text-[13px] font-bold">
            {t.selected}: {selected.size}
          </span>
          <button
            type="button"
            onClick={() => void removeSelected()}
            className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-bg)]"
          >
            {t.deleteSelected}
          </button>
          <button
            type="button"
            onClick={() => setSelected(new Set())}
            className="text-[13px] font-bold opacity-70 hover:opacity-100"
          >
            {t.cancel}
          </button>
        </div>
      ) : null}

      {list.status === "loading" ? (
        <ListSkeleton rows={4} height={140} label={t.loading} />
      ) : null}

      {list.status === "error" ? (
        <ErrorState
          message={list.error ?? t.loadFailed}
          retryLabel={t.retry}
          onRetry={list.reload}
        />
      ) : null}

      {list.status === "ready" && list.items.length === 0 ? (
        <EmptyState
          title={applied ? t.nothingFoundTitle : t.notesEmptyTitle}
          lead={applied ? t.nothingFoundLead : t.notesEmptyLead}
        />
      ) : null}

      {list.status === "ready" && list.items.length > 0 ? (
        <div className="grid gap-4 @min-[900px]/app:grid-cols-2">
          {list.items.map((note) => (
            <NoteCard
              key={note.id}
              note={note}
              locale={locale}
              selected={selected}
              toggle={toggle}
              editing={editing}
              setEditing={setEditing}
              draft={draft}
              setDraft={setDraft}
              saveComment={saveComment}
              removeOne={removeOne}
            />
          ))}
        </div>
      ) : null}

      {list.cursor ? (
        <LoadMore
          label={t.loadMore}
          loadingLabel={t.loading}
          isLoading={list.isLoadingMore}
          onClick={list.loadMore}
        />
      ) : null}
    </>
  );
}
