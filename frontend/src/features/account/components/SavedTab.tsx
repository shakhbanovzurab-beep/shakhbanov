"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { fetchFavorites, removeFavorites } from "@/features/account/api/client";
import { useCursorList } from "@/features/account/lib/useCursorList";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { FavoriteItem } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate, formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { HeartIcon } from "@/shared/ui/HeartIcon";
import { EmptyState, ErrorState, ListSkeleton, LoadMore } from "@/shared/ui/States";
import { useToast } from "@/shared/ui/Toaster";
import { postPath } from "@/shared/lib/post-path";

/**
 * Избранное.
 *
 * Список показывается одинаково и в кабинете, и на странице `/favorites`: это
 * один компонент, а не две расходящиеся копии. Состояние «сохранено» едино во
 * всём приложении — кнопка под статьёй и эта вкладка ходят к одним ручкам, и
 * снятое здесь тут же снято там.
 *
 * Материал, снятый с публикации после сохранения, остаётся видимым. Прежде
 * такая запись просто исчезала из выдачи, но оставалась в счётчике: читатель
 * видел «двенадцать материалов» и одиннадцать карточек и не мог убрать
 * двенадцатый, потому что его не было на экране.
 */
export function SavedTab({
  locale,
  showHeading = true,
}: {
  locale: Locale;
  /** Отдельная страница избранного уже несёт заголовок первого уровня. */
  showHeading?: boolean;
}) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const load = useCallback(
    (cursor: string | null, signal: AbortSignal) => fetchFavorites(cursor, signal),
    [],
  );
  const list = useCursorList<FavoriteItem>("saved", load, t.loadFailed);

  const drop = useCallback(
    async (ids: string[]) => {
      if (ids.length === 0) return;
      const removing = new Set(ids);
      list.replace((items) => items.filter((row) => !removing.has(row.post_id)));
      setSelected(new Set());
      try {
        await removeFavorites(ids);
        notify(t.favRemoved);
      } catch (caught) {
        list.reload();
        notify(errorMessage(caught, t.actionFailed), "error");
      }
    },
    [list, notify, t.actionFailed, t.favRemoved],
  );

  const toggle = useCallback((id: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  return (
    <>
      <div className="mb-[18px] flex flex-wrap items-baseline gap-3.5">
        {showHeading ? (
          <h2 className="m-0 text-[26px] tracking-[-0.03em]">{t.saved}</h2>
        ) : null}
        <span className="flex-1" />
        {selected.size > 0 ? (
          <>
            <span className="text-[13px] font-bold">
              {t.selected}: {selected.size}
            </span>
            <button
              type="button"
              onClick={() => void drop([...selected])}
              className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-bg)]"
            >
              {t.deleteSelected}
            </button>
          </>
        ) : null}
      </div>

      {list.status === "loading" ? (
        <ListSkeleton rows={3} height={132} label={t.loading} />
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
          title={t.emptyFavTitle}
          action={
            <Link
              href={localizedPath("/blog", locale)}
              className="lift inline-flex rounded-full bg-[var(--color-accent)] px-7 py-[13px] text-[15px] font-bold text-[var(--color-on-accent)]"
            >
              {t.browse}
            </Link>
          }
        />
      ) : null}

      {list.status === "ready" && list.items.length > 0 ? (
        <div className="grid gap-4 @min-[900px]/app:grid-cols-2">
          {list.items.map((item) => (
            <article
              key={item.post_id}
              className="flex items-start gap-3.5 rounded-[26px] bg-[var(--color-bg)] p-5"
              style={
                selected.has(item.post_id)
                  ? { boxShadow: "inset 0 0 0 1px var(--color-accent)" }
                  : undefined
              }
            >
              <input
                type="checkbox"
                checked={selected.has(item.post_id)}
                onChange={() => toggle(item.post_id)}
                aria-label={t.select}
                className="mt-1.5 size-4 flex-none accent-[var(--color-accent)]"
              />
              <div className="min-w-0 flex-1">
                {/* Версия на другом языке здесь не показывается (D-05): ссылка
                    увела бы на адрес, которого в этом языке нет. */}
                {item.post && item.post.locale === locale ? (
                  <>
                    <span className="mb-2 block text-[11px] tracking-[0.06em] opacity-64">
                      {item.post.category?.name ?? ""}
                    </span>
                    <Link
                      href={localizedPath(postPath(item.post), locale)}
                      className="block font-[family-name:var(--font-heading)] text-[22px] leading-[1.15] tracking-[-0.02em]"
                    >
                      {item.post.title}
                    </Link>
                    <p className="mt-2 mb-0 line-clamp-2 text-[14px] leading-[1.5] opacity-75">
                      {item.post.lead}
                    </p>
                    <p className="mt-2.5 mb-0 text-[12.5px] opacity-60">
                      {formatReadingTime(item.post.reading_time_minutes, locale)} ·{" "}
                      {formatDate(item.post.published_at, locale)} · {t.favAdded}{" "}
                      {formatDate(item.added_at, locale)}
                    </p>
                  </>
                ) : (
                  <>
                    <p className="m-0 text-[15px] font-semibold opacity-70">{t.favGoneTitle}</p>
                    <p className="mt-1.5 mb-0 text-[13.5px] leading-[1.5] opacity-60">
                      {t.favGoneLead}
                    </p>
                  </>
                )}
                <button
                  type="button"
                  onClick={() => void drop([item.post_id])}
                  className="mt-3 text-[13px] font-bold text-[var(--color-danger)] opacity-80 hover:opacity-100"
                >
                  {t.favRemove}
                </button>
              </div>
              <span className="grid size-9 flex-none place-items-center rounded-full bg-[var(--color-surface)] text-[var(--color-accent)]">
                <HeartIcon filled size={17} />
              </span>
            </article>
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
