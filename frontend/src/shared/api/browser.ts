"use client";

/**
 * HTTP-клиент для браузера.
 *
 * Отличается от серверного (`client.ts`) одним, но важным: он умеет продлить
 * сессию. Access-токен живёт четверть часа, refresh лежит в httpOnly-cookie —
 * и до этого модуля никто не пытался обменять второй на первый. Читатель,
 * оставивший вкладку открытой на двадцать минут, молча превращался в гостя:
 * кабинет отвечал 401, аватар в шапке исчезал, а живая сессия в cookie при
 * этом никуда не девалась.
 *
 * Обновление идёт одной попыткой и одним запросом на всех: десять параллельных
 * загрузок вкладки, получивших 401 одновременно, не должны десять раз крутить
 * ротацию refresh-токена — сервер отзывает прежний при каждой, и девять из
 * десяти получили бы отказ, а заодно погасили бы сессию как «повторно
 * использованную».
 */

import { browserLocale } from "@/shared/lib/browser-locale";

const PREFIX = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly retryAfter: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ErrorBody = { error?: { code?: string; message?: string } };

export type ApiOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Тело формы: используется загрузкой аватара, Content-Type ставит браузер. */
  form?: FormData;
  signal?: AbortSignal;
  /**
   * Продлевать ли сессию после 401. Выключается у входа: там 401 — ответ на
   * неверный код или развилку второго фактора, а не истёкший токен, и
   * повтор запроса с тем же кодом лишь потратил бы попытку.
   */
  refresh?: boolean;
};

/** Единственное обновление сессии в полёте; остальные ждут его. */
let refreshing: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${PREFIX}/auth/refresh`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

/** Дописывает язык читателя в адрес запроса; зачем — см. `browserLocale`. */
function withLocale(path: string): string {
  return `${path}${path.includes("?") ? "&" : "?"}locale=${browserLocale()}`;
}

async function send(path: string, options: ApiOptions): Promise<Response> {
  const { method = "GET", body, form, signal } = options;
  return fetch(`${PREFIX}${withLocale(path)}`, {
    method,
    credentials: "same-origin",
    signal,
    headers: form ? undefined : { "Content-Type": "application/json" },
    body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
  });
}

/**
 * Выполняет запрос к API и разбирает ответ.
 *
 * Один повтор после 401 — и только после успешного обновления сессии. Второй
 * 401 означает, что читатель действительно вышел, и повторять дальше нечего.
 */
export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
  let response = await send(path, options);
  if (response.status === 401 && options.refresh !== false && (await refreshSession())) {
    response = await send(path, options);
  }

  if (!response.ok) {
    const parsed = (await response.json().catch(() => ({}))) as ErrorBody;
    const retryAfter = Number(response.headers.get("retry-after"));
    throw new ApiError(
      response.status,
      parsed.error?.code ?? "unknown",
      parsed.error?.message ?? response.statusText,
      Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : null,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Сообщение об ошибке, пригодное для показа читателю. */
export function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message) return error.message;
  return fallback;
}

/** Отменённый запрос — не ошибка: так уходит размонтированный компонент. */
export function isAborted(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}
