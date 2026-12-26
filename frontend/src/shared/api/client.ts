import "server-only";

import { cookies, headers } from "next/headers";

import { resolveLocale } from "@/shared/lib/locale";

/**
 * HTTP-клиент для серверных компонентов.
 *
 * На сервере ходим по внутреннему адресу контейнера, минуя публичный домен:
 * это экономит один сетевой перелёт и не зависит от внешнего DNS.
 */
const INTERNAL_API_URL = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
const API_PREFIX = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ErrorBody = { error?: { code?: string; message?: string } };

export type RequestOptions = {
  /** Через сколько секунд перепроверить кэш; 0 отключает кэширование. */
  revalidate?: number;
  /** Теги для точечной инвалидации через revalidateTag. */
  tags?: string[];
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Передавать ли cookie и язык читателя. Для персональных данных обязательно. */
  withUser?: boolean;
};

/**
 * Дописывает язык в адрес запроса.
 *
 * Язык уходит параметром адреса, а не заголовком, из-за кэша. Ответы
 * непользовательских запросов Next кэширует по адресу и параметрам запроса;
 * заголовки в ключ не входят. Пока язык передавался только заголовком, обе
 * языковые версии страницы делили одну запись кэша, и на `/en/...` приезжал
 * русский текст — тот, который просто закэшировался первым. С параметром у
 * каждого языка своя запись.
 *
 * Заодно это чинит и вторую половину беды: `buildHeaders` не передаёт
 * `accept-language` при `withUser: false`, то есть язык до API не доходил
 * вовсе и тот всегда отдавал версию по умолчанию.
 */
function withLocale(path: string, locale: string): string {
  return `${path}${path.includes("?") ? "&" : "?"}locale=${locale}`;
}

/** Собирает заголовки запроса, включая контекст читателя. */
async function buildHeaders(withUser: boolean): Promise<HeadersInit> {
  const result: Record<string, string> = { "Content-Type": "application/json" };
  if (!withUser) return result;

  const [cookieStore, headerStore] = await Promise.all([cookies(), headers()]);
  const cookie = cookieStore.toString();
  if (cookie) result.Cookie = cookie;

  // Страну и устройство бэкенд определяет сам, но заголовки прокси нужно донести.
  for (const name of ["accept-language", "user-agent", "cf-ipcountry", "x-forwarded-for"]) {
    const value = headerStore.get(name);
    if (value) result[name] = value;
  }
  return result;
}

/** Выполняет запрос к API и разбирает ответ. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { revalidate, tags, method = "GET", body, withUser = false } = options;

  const locale = await resolveLocale();
  const response = await fetch(`${INTERNAL_API_URL}${API_PREFIX}${withLocale(path, locale)}`, {
    method,
    headers: await buildHeaders(withUser),
    body: body === undefined ? undefined : JSON.stringify(body),
    // Персональные ответы кэшировать нельзя: они разные для разных читателей.
    cache: withUser ? "no-store" : undefined,
    next: withUser ? undefined : { revalidate: revalidate ?? 60, tags },
  });

  if (!response.ok) {
    const parsed = (await response.json().catch(() => ({}))) as ErrorBody;
    throw new ApiError(
      response.status,
      parsed.error?.code ?? "unknown",
      parsed.error?.message ?? response.statusText,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Возвращает null вместо ошибки 404 — удобно для необязательных блоков. */
export async function apiFetchOptional<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T | null> {
  try {
    return await apiFetch<T>(path, options);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}
