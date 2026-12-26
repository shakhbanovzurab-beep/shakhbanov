"use client";

import { api } from "@/shared/api/browser";
import type { UnreadCount } from "@/shared/api/activity-types";

/**
 * Число непрочитанных уведомлений — одно на приложение, живое.
 *
 * Опрос раз в минуту был компромиссом: ответ на комментарий читатель видел не
 * тогда, когда он пришёл, а в среднем через полминуты, и платил за это
 * запросом в минуту с каждой открытой вкладки. Здесь поток событий: сервер
 * сам присылает новое число, как только оно изменилось.
 *
 * Соединение одно, сколько бы компонентов число ни спросило, и открывается
 * оно по первому подписчику, а закрывается по уходу последнего. Хранилище
 * внешнее для React — бейдж в шапке и лента в кабинете живут в разных
 * поддеревьях, общего состояния у них нет, а показывать разные числа они не
 * вправе.
 *
 * У потока три страховки, и каждая закрывает свой отказ. Медленный опрос —
 * на случай прокси, который режет `text/event-stream`. Проверка при
 * возвращении на вкладку — потому что фоновые вкладки браузер усыпляет.
 * Обращение к обычной ручке после обрыва — потому что оборвать поток может
 * истёкший access-токен, а обычный запрос умеет продлить сессию.
 */

/** Медленная страховка: раз в пять минут, а не раз в минуту. */
const POLL_MS = 5 * 60_000;
/** Не чаще одного восстановления в такое окно, каким бы частым ни был обрыв. */
const RECOVER_COOLDOWN_MS = 10_000;

let count = 0;
let source: EventSource | null = null;
let timer: number | null = null;
let lastRecovery = 0;
const listeners = new Set<() => void>();

function emit(next: number): void {
  if (next === count) return;
  count = next;
  for (const listener of listeners) listener();
}

/**
 * Ставит новое число, полученное не из потока.
 *
 * Зовут действия кабинета: прочитанное здесь обязано погасить бейдж в шапке
 * немедленно, не дожидаясь, пока то же число приедет обратно потоком.
 */
export function publishUnread(unread: number): void {
  emit(unread);
}

async function refresh(): Promise<void> {
  try {
    emit((await api<UnreadCount>("/notifications/unread")).unread);
  } catch {
    // Счётчик — украшение шапки: его отказ не должен ничего ломать.
  }
}

/** Обычный запрос после обрыва потока: он же продлевает истёкшую сессию. */
function recover(): void {
  const now = Date.now();
  if (now - lastRecovery < RECOVER_COOLDOWN_MS) return;
  lastRecovery = now;
  void refresh();
}

function onVisible(): void {
  if (document.visibilityState === "visible") void refresh();
}

function connect(): void {
  // Поток открывается сам и сам переподключается: интервал повтора присылает
  // сервер полем `retry`.
  source = new EventSource("/api/v1/notifications/stream");
  source.addEventListener("unread", (event) => {
    try {
      const payload = JSON.parse((event as MessageEvent<string>).data) as UnreadCount;
      if (typeof payload.unread === "number") emit(payload.unread);
    } catch {
      // Мусор в кадре потока — не повод гасить счётчик.
    }
  });
  source.addEventListener("error", recover);

  timer = window.setInterval(() => void refresh(), POLL_MS);
  document.addEventListener("visibilitychange", onVisible);
  void refresh();
}

function disconnect(): void {
  source?.close();
  source = null;
  if (timer !== null) window.clearInterval(timer);
  timer = null;
  document.removeEventListener("visibilitychange", onVisible);
}

export function subscribeUnread(onChange: () => void): () => void {
  listeners.add(onChange);
  if (source === null) connect();
  return () => {
    listeners.delete(onChange);
    if (listeners.size === 0) disconnect();
  };
}

export function readUnread(): number {
  return count;
}

/** Снимок для сервера: до подключения непрочитанного нет по определению. */
export function serverUnread(): number {
  return 0;
}
