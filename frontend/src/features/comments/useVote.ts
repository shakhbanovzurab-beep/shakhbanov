"use client";

import { useOptimistic, useState, useTransition } from "react";

type Tally = { ups: number; downs: number; myVote: number };

/**
 * Голос за комментарий.
 *
 * Голоса «за» и «против» — два независимых счётчика: минус читателя
 * прибавляется к своему, а не вычитается из чужих плюсов. Один читатель
 * держит один голос: повторное нажатие по своей же стрелке его снимает,
 * нажатие по встречной — переносит.
 *
 * Счётчики обновляются оптимистично, а расходится с сервером им негде: он
 * возвращает те же два числа, и они замещают предположение.
 */
export function useVote(commentId: string, initial: Tally) {
  const [tally, setTally] = useState(initial);
  const [hasFailed, setHasFailed] = useState(false);
  const [isPending, startTransition] = useTransition();

  const [optimistic, apply] = useOptimistic(tally, (current, next: number) => ({
    ups: current.ups - (current.myVote > 0 ? 1 : 0) + (next > 0 ? 1 : 0),
    downs: current.downs - (current.myVote < 0 ? 1 : 0) + (next < 0 ? 1 : 0),
    myVote: next,
  }));

  const vote = (value: number) => {
    const next = optimistic.myVote === value ? 0 : value;
    startTransition(async () => {
      apply(next);
      setHasFailed(false);
      try {
        const response = await fetch(`/api/v1/comments/${commentId}/vote`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ value: next }),
        });
        if (!response.ok) {
          // Чаще всего это 401 после истечения сессии. Оптимистичное значение
          // откатится само, но молчаливый откат читается как сбой интерфейса.
          setHasFailed(true);
          return;
        }
        const data = (await response.json()) as { ups: number; downs: number; my_vote: number };
        setTally({ ups: data.ups, downs: data.downs, myVote: data.my_vote });
      } catch {
        setHasFailed(true);
      }
    });
  };

  return { tally: optimistic, vote, hasFailed, isPending };
}
