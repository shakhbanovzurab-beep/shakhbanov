"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import type { Page } from "@/shared/api/types";
import type { Comment } from "@/shared/api/activity-types";
import { browserLocale } from "@/shared/lib/browser-locale";

export type CommentSort = "new" | "popular";

/** Сколько корневых веток запрашивается за раз — как на сервере. */
const PAGE_SIZE = 50;

/**
 * Страница обсуждения. `total` — число корневых веток, по нему листают;
 * `count` — все видимые комментарии вместе с ответами, его и видит читатель.
 */
type CommentPage = Page<Comment> & { count: number };

/**
 * Голоса «за» по всей ветке — по ним сортируются «Популярные».
 *
 * Минусы в счёт не идут: они живут отдельным счётчиком и чужие плюсы не
 * отменяют, иначе спорная, но живая ветка проваливалась бы вниз.
 */
function threadScore(comment: Comment): number {
  let total = comment.ups;
  for (const reply of comment.replies) total += threadScore(reply);
  return total;
}

/**
 * Загружает обсуждение материала.
 *
 * Дерево тянется после гидратации: комментарии не нужны поисковым роботам и
 * не должны задерживать первый байт статьи. Хук общий для блока под статьёй
 * и для отдельной страницы обсуждения — логика загрузки в одном месте.
 */
export function useComments(postId: string, sort: CommentSort = "new") {
  const [comments, setComments] = useState<Comment[]>([]);
  const [count, setCount] = useState(0);
  // Счётчик перезагрузок: свой комментарий должен появиться сразу после
  // отправки, иначе публикация без ручной модерации выглядит как её отсутствие.
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    // Страница, а не всё дерево. Прежде сервер отдавал каждый одобренный
    // комментарий материала разом, и объём ответа определяла самая
    // обсуждаемая статья на сайте.
    // Обсуждение у каждой языковой версии своё: язык страницы уходит явно,
    // и на английской статье не появляются русские комментарии.
    const query = `limit=${PAGE_SIZE}&locale=${browserLocale()}`;
    fetch(`/api/v1/posts/${postId}/comments?${query}`, { signal: controller.signal })
      .then((response) =>
        response.ok
          ? (response.json() as Promise<CommentPage>)
          : { items: [], total: 0, count: 0, limit: PAGE_SIZE, offset: 0 },
      )
      .then((page) => {
        setComments(page.items);
        setCount(page.count);
      })
      .catch(() => {
        // Обсуждение — дополнение к статье: её чтение не должно от него зависеть.
      });
    return () => controller.abort();
  }, [postId, version]);

  const sorted = useMemo(() => {
    // «Свежие» — по дате, а не в порядке ответа сервера: он отдаёт дерево от
    // старых к новым, и без сортировки переключатель ничего не менял.
    if (sort === "new") {
      return [...comments].sort(
        (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at),
      );
    }
    return [...comments].sort((a, b) => threadScore(b) - threadScore(a));
  }, [comments, sort]);

  return { comments: sorted, count, reload };
}
