"use client";

import { useCallback, useEffect, useState } from "react";

import { api, isAborted } from "@/shared/api/browser";
import type { FavoriteToggled } from "@/shared/api/activity-types";
import { HeartIcon } from "@/shared/ui/HeartIcon";
import { useToast } from "@/shared/ui/Toaster";

type Labels = {
  save: string;
  saved: string;
  guest: string;
  failed: string;
};

/**
 * Размеры кнопки: обычный — под заголовком статьи, крупный — на первом экране
 * главной, где она стоит рядом с «Читать» и обязана быть ей под стать.
 */
const SHAPE = {
  md: "px-[18px] py-2.5 text-[14px]",
  lg: "px-[22px] py-[13px] text-[15px]",
} as const;

export type SaveButtonSize = keyof typeof SHAPE;

/**
 * Кнопка «сохранить» на странице материала.
 *
 * До неё в избранное нельзя было добавить ничего: ручки `PUT /favorites/{id}`
 * и `DELETE /favorites/{id}` существовали, но ни один элемент интерфейса их не
 * вызывал, а кнопка под заголовком статьи была ссылкой на пустую страницу
 * избранного. Раздел кабинета при этом обещал список сохранённого.
 *
 * Состояние догружается отдельным запросом и только для вошедшего: страница
 * материала кэшируется одна на всех, и персональный признак в её HTML сделал
 * бы этот кэш персональным.
 *
 * Нажатие оптимистично, отказ откатывает. Идемпотентность на стороне сервера:
 * второе нажатие подряд — это не вторая запись, а та же самая.
 */
export function FavoriteButton({
  postId,
  isGuest,
  labels,
  size = "md",
}: {
  postId: string;
  isGuest: boolean;
  labels: Labels;
  size?: SaveButtonSize;
}) {
  const [fetched, setFetched] = useState<boolean | null>(null);
  const [isBusy, setBusy] = useState(false);
  const notify = useToast();

  useEffect(() => {
    if (isGuest) return;
    const controller = new AbortController();
    api<{ saved: string[] }>(`/favorites/state?post_ids=${postId}`, {
      signal: controller.signal,
    })
      .then((state) => setFetched(state.saved.includes(postId)))
      .catch((error: unknown) => {
        // Отказ читается как «не сохранено»: кнопка остаётся рабочей, а
        // повторное нажатие идёт к серверу, который знает правду.
        if (!isAborted(error)) setFetched(false);
      });
    return () => controller.abort();
  }, [postId, isGuest]);

  // Гость ничего не сохранял по определению — состояние выводится, а не
  // выставляется эффектом: синхронный setState внутри эффекта даёт лишний
  // каскад отрисовок на каждой карточке ленты.
  const isSaved = isGuest ? false : fetched;

  const toggle = useCallback(async () => {
    if (isGuest) {
      notify(labels.guest, "error");
      return;
    }
    const next = !isSaved;
    setFetched(next);
    setBusy(true);
    try {
      await api<FavoriteToggled>(`/favorites/${postId}`, {
        method: next ? "PUT" : "DELETE",
      });
    } catch {
      setFetched(!next);
      notify(labels.failed, "error");
    } finally {
      setBusy(false);
    }
  }, [isGuest, isSaved, labels.failed, labels.guest, notify, postId]);

  const active = isSaved === true;
  return (
    <button
      type="button"
      onClick={toggle}
      disabled={isBusy || isSaved === null}
      aria-pressed={active}
      aria-label={active ? labels.saved : labels.save}
      className={`lift flex items-center gap-2 rounded-full border border-[var(--color-divider)] font-semibold hover:bg-[var(--color-surface)] disabled:opacity-70 ${SHAPE[size]}`}
      style={active ? { borderColor: "var(--color-accent)" } : undefined}
    >
      <span className="flex text-[var(--color-accent)]">
        <HeartIcon filled={active} />
      </span>
      {active ? labels.saved : labels.save}
    </button>
  );
}
