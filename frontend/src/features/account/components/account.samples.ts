import { vi } from "vitest";

import type { OAuthLink, OAuthProvider, SessionInfo, User } from "@/shared/api/account-types";

/**
 * Образцы данных и подменённый API для характеризационных наборов кабинета.
 *
 * Вкладки кабинета ходят в API только через `fetch`, поэтому подменяется он,
 * а не клиент: снимок фиксирует и разметку, и то, какие запросы ушли.
 */

/** Запрос, который ушёл в API: метод, путь без префикса и без языка, тело. */
export type Call = { method: string; path: string; body: unknown };

/** Ответ по ключу «МЕТОД /путь»; `null` — пустой ответ 204. */
export type Routes = Record<string, unknown>;

/**
 * Подменяет `fetch` и записывает запросы.
 *
 * Ключ сначала ищется с запросной строкой, потом без неё. Запрос без образца
 * получает 500: снимок покажет и его, и то, как вкладка пережила отказ.
 */
export function stubApi(routes: Routes): Call[] {
  const calls: Call[] = [];
  const fake = vi.fn((input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    url.searchParams.delete("locale");
    const bare = url.pathname.replace(/^\/api\/v1/, "");
    const path = `${bare}${url.search}`;
    const method = init?.method ?? "GET";
    const raw = init?.body;
    calls.push({ method, path, body: typeof raw === "string" ? JSON.parse(raw) : null });
    const key = `${method} ${path}`;
    const hit = key in routes ? routes[key] : routes[`${method} ${bare}`];
    if (hit === undefined) {
      return Promise.resolve(Response.json({ error: { code: "no_sample", message: `нет образца для ${key}` } }, { status: 500 }));
    }
    return Promise.resolve(hit === null ? new Response(null, { status: 204 }) : Response.json(hit));
  });
  vi.stubGlobal("fetch", fake);
  return calls;
}

/**
 * Разметка для снимка: по тегу на строку, идентификаторы `useId` — по
 * порядку появления. Номер, который выдал React, зависит от порядка монтажа,
 * а не от того, что видит читатель.
 */
export function markup(node: Element): string {
  const ids = new Map<string, string>();
  return node.innerHTML
    .replace(/«r[0-9a-z]+»|:r[0-9a-z]+:/g, (id) => {
      if (!ids.has(id)) ids.set(id, `«id${ids.size + 1}»`);
      return ids.get(id) ?? id;
    })
    .replace(/></g, ">\n<");
}

export const USER: User = {
  id: "u-1",
  email: "reader@example.com",
  display_name: "Анна Читатель",
  slug: "anna",
  bio: "Учусь анализу данных.",
  avatar_url: null,
  links: { github: "https://github.com/anna", telegram: "https://t.me/anna" },
  role: "reader",
  locale: "ru",
  theme: "system",
  created_at: "2026-01-02T10:00:00Z",
  updated_at: "2026-03-04T10:00:00Z",
  email_verified: true,
  has_password: true,
  service_login: false,
  pending_email: null,
  settings: {
    email_digest: true,
    digest_weekday: 0,
    digest_hour: 9,
    timezone: "Europe/Moscow",
    reply_notifications: true,
    reply_emails: false,
    post_notifications: true,
    push_replies: true,
    push_reactions: false,
    push_posts: true,
    push_account: true,
    personalized_feed: true,
    profile_public: false,
  },
};

export const PENDING_USER: User = {
  ...USER,
  pending_email: {
    new_email: "new@example.com",
    expires_at: "2026-03-05T12:30:00Z",
    sends_left: 2,
  },
};

export const SESSIONS: SessionInfo[] = [
  {
    id: "s-1",
    browser: "Firefox 140",
    os: "Linux",
    ip_hint: "203.0.113.0/24",
    created_at: "2026-02-01T10:00:00Z",
    last_seen_at: "2026-02-20T10:00:00Z",
    expires_at: "2026-03-20T10:00:00Z",
    is_current: true,
  },
  {
    id: "s-2",
    browser: "Safari 19",
    os: "iOS",
    ip_hint: null,
    created_at: "2026-01-05T10:00:00Z",
    last_seen_at: "2026-02-18T10:00:00Z",
    expires_at: "2026-03-18T10:00:00Z",
    is_current: false,
  },
];

export const PROVIDERS: OAuthProvider[] = [
  { key: "github", title: "GitHub", client_id: "gh-client" },
  { key: "yandex", title: "Яндекс", client_id: "ya-client" },
];

export const LINKS: OAuthLink[] = [
  { provider: "github", title: "GitHub", email: "anna@github.example", linked_at: "2026-01-10T10:00:00Z" },
];
