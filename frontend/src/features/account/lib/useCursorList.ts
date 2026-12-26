"use client";

import { useCallback, useEffect, useState } from "react";

import { errorMessage, isAborted } from "@/shared/api/browser";
import type { CursorPage } from "@/shared/api/types";

/** Загрузчик страницы: курсор и сигнал отмены — всё, что ему нужно снаружи. */
export type PageLoader<T> = (
  cursor: string | null,
  signal: AbortSignal,
) => Promise<CursorPage<T>>;

export type CursorList<T> = {
  items: T[];
  /** Замена списка для оптимистичных правок: удалили строку — она исчезла. */
  replace: (update: (items: T[]) => T[]) => void;
  cursor: string | null;
  status: "loading" | "ready" | "error";
  error: string | null;
  isLoadingMore: boolean;
  loadMore: () => void;
  reload: () => void;
};

/**
 * Курсорная лента: первая страница, подгрузка следующих, три состояния.
 *
 * Один хук на четыре раздела кабинета — уведомления, комментарии, заметки и
 * избранное. Раньше каждый из них нёс бы свою копию одного и того же цикла
 * «загрузили, показали скелет, показали ошибку, добавили страницу», и
 * расходились бы они на первой же правке.
 *
 * Состояние загрузки **выводится**, а не выставляется. Разница не
 * стилистическая: выставленное синхронно внутри эффекта, оно вызывает лишний
 * каскад отрисовок на каждой смене фильтра, и React Compiler отказывается
 * оптимизировать такой компонент целиком. Здесь результат помечен отпечатком
 * запроса, и «загружается» — это просто «отпечаток ответа ещё не совпал с
 * отпечатком запроса». Тем же снимается гонка: ответ на отменённый запрос не
 * может подменить более свежий.
 */
export function useCursorList<T>(
  key: string,
  load: PageLoader<T>,
  failMessage: string,
): CursorList<T> {
  const [result, setResult] = useState<{
    stamp: string;
    items: T[];
    cursor: string | null;
  } | null>(null);
  const [failure, setFailure] = useState<{ stamp: string; message: string } | null>(null);
  const [generation, setGeneration] = useState(0);
  const [isLoadingMore, setLoadingMore] = useState(false);

  const stamp = `${key}#${generation}`;

  useEffect(() => {
    const controller = new AbortController();
    load(null, controller.signal)
      .then((page) => {
        setResult({ stamp, items: page.items, cursor: page.next_cursor });
      })
      .catch((caught: unknown) => {
        if (isAborted(caught)) return;
        setFailure({ stamp, message: errorMessage(caught, failMessage) });
      });
    return () => controller.abort();
  }, [stamp, load, failMessage]);

  const fresh = result?.stamp === stamp ? result : null;
  const failed = failure?.stamp === stamp ? failure : null;
  const status = fresh ? "ready" : failed ? "error" : "loading";

  const replace = useCallback(
    (update: (items: T[]) => T[]) => {
      setResult((current) =>
        current === null ? current : { ...current, items: update(current.items) },
      );
    },
    [],
  );

  const reload = useCallback(() => setGeneration((value) => value + 1), []);

  const loadMore = useCallback(() => {
    const cursor = fresh?.cursor;
    if (!cursor || isLoadingMore) return;
    setLoadingMore(true);
    load(cursor, new AbortController().signal)
      .then((page) => {
        setResult((current) =>
          current === null || current.stamp !== stamp
            ? current
            : { ...current, items: [...current.items, ...page.items], cursor: page.next_cursor },
        );
      })
      .catch(() => {
        // Подгрузка следующей страницы — не отказ всего списка: то, что уже
        // показано, остаётся на экране, а кнопка возвращается в исходное
        // состояние и её можно нажать снова.
      })
      .finally(() => setLoadingMore(false));
  }, [fresh?.cursor, isLoadingMore, load, stamp]);

  return {
    items: fresh?.items ?? [],
    replace,
    cursor: fresh?.cursor ?? null,
    status,
    error: failed?.message ?? null,
    isLoadingMore,
    loadMore,
    reload,
  };
}
