/**
 * Мысль Leo для шапки панели.
 *
 * Бэкенд отдаёт одну короткую реплику на языке читателя и сам следит за
 * тем, чтобы их запас не кончался. Здесь остаётся только спросить и
 * промолчать при неудаче: подпись в шапке — украшение, и ронять из-за неё
 * панель или показывать ошибку незачем.
 */

import type { Locale } from "@/shared/api/types";

import { getVisitorId } from "./visitor-id";

/** Как часто Leo думает заново, пока панель открыта. */
export const MOOD_INTERVAL_MS = 45_000;

/**
 * Мысль, которой этот читатель ещё не видел.
 *
 * Идентификатор браузера уходит на сервер: по нему там отсекается всё уже
 * показанное. Повтор мысли выдал бы заготовку — а Leo должен думать, а не
 * прокручивать плёнку.
 */
export async function fetchMood(locale: Locale, signal: AbortSignal): Promise<string | null> {
  try {
    const viewer = encodeURIComponent(getVisitorId());
    const response = await fetch(`/api/v1/leo/mood?locale=${locale}&viewer=${viewer}`, { signal });
    if (!response.ok) return null;
    const payload = (await response.json()) as { text?: string };
    return payload.text?.trim() || null;
  } catch {
    // Сеть отвалилась или запрос отменён при закрытии панели.
    return null;
  }
}
