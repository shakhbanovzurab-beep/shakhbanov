/**
 * Отправка поведенческих событий в `/api/v1/events`.
 *
 * Контекст читателя (страна, устройство, язык, идентификатор гостя) добавляет
 * сервер, поэтому клиент шлёт только сам факт события. Телеметрия никогда не
 * должна мешать чтению: все ошибки гасятся, а на уходе со страницы события
 * уходят через `sendBeacon`, который переживает закрытие вкладки.
 *
 * События уходят только с согласия на «Статистику и рекомендации»: история
 * чтения по идентификатору в cookie — персональные данные. Без согласия не
 * уходит ничего, и сервер не выдаёт гостю идентификатор: его выдаёт ответ на
 * первое событие.
 */

import { isGranted, readConsent } from "@/features/legal/lib/consent-store";

export type TrackedEvent = {
  event_type:
    | "post_view"
    | "post_scroll"
    | "post_read_complete"
    | "post_impression"
    | "rec_click";
  post_id?: string;
  surface?: string;
  position?: number;
  scroll_depth?: number;
  dwell_seconds?: number;
};

// Слеш на конце обязателен: без него FastAPI отвечает редиректом, а лишний
// переход телеметрии не нужен ни на уходе со страницы, ни в обычном запросе.
const ENDPOINT = "/api/v1/events/";
const BATCH_ENDPOINT = "/api/v1/events/batch";
/** Совпадает с `MAX_BATCH_SIZE` на сервере: пачку сверх лимита он отклонит. */
const MAX_BATCH_SIZE = 50;

/** Тип обязателен: без него сервер не разберёт тело маячка как JSON. */
function asJsonBlob(body: unknown): Blob {
  return new Blob([JSON.stringify(body)], { type: "application/json" });
}

/**
 * Отправляет пачку событий.
 *
 * `beacon` включается на уходе со страницы: обычный fetch в этот момент
 * браузер отменяет вместе с документом. В остальных случаях идёт fetch —
 * он доносит до браузера cookie гостя из ответа сервера.
 */
export function trackEvents(
  events: TrackedEvent[],
  { beacon = false } = {},
): Promise<void> {
  if (events.length === 0 || typeof window === "undefined") return Promise.resolve();
  if (!isGranted(readConsent(), "analytics")) return Promise.resolve();

  const batch = events.slice(0, MAX_BATCH_SIZE);
  const single = batch.length === 1;
  const url = single ? ENDPOINT : BATCH_ENDPOINT;
  const body = single ? batch[0] : { events: batch };

  if (beacon && navigator.sendBeacon?.(url, asJsonBlob(body))) return Promise.resolve();

  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    // keepalive позволяет запросу пережить переход, если маячок недоступен.
    keepalive: beacon,
  })
    .then(() => undefined)
    .catch(() => {
      // Потеря телеметрии не повод показывать читателю ошибку.
    });
}

/** Отправляет одно событие. */
export function trackEvent(event: TrackedEvent, options?: { beacon?: boolean }): Promise<void> {
  return trackEvents([event], options);
}

// Строгий режим React монтирует эффекты дважды: без окна подавления каждый
// заход в статью на разработке давал бы два просмотра.
const DEDUPE_WINDOW_MS = 2000;
const lastView = new Map<string, number>();

/** Отправляет просмотр материала, гася повторный вызов того же монтирования. */
export function trackPostView(postId: string): void {
  const now = Date.now();
  const previous = lastView.get(postId);
  if (previous !== undefined && now - previous < DEDUPE_WINDOW_MS) return;
  lastView.set(postId, now);
  void trackEvent({ event_type: "post_view", post_id: postId });
}
