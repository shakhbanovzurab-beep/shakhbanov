import { vi } from "vitest";

/**
 * Подмены для тестов окна входа.
 *
 * В тестовом DOM у `dialog` нет ни `showModal`, ни `close`: окно открывается
 * и закрывается атрибутом, как это делает браузер. API подменяется на уровне
 * `fetch`, как в наборах кабинета: снимок фиксирует, какие запросы ушли.
 */
export function polyfillDialog(): void {
  const proto = window.HTMLDialogElement.prototype as HTMLDialogElement & {
    showModal?: () => void;
  };
  proto.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  proto.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
  };
}

/** Ответ сервера на путь вида `POST /auth/email`. */
export type Reply = { status: number; body?: unknown; headers?: Record<string, string> };
export type Call = { method: string; path: string; body: unknown };

export function failure(status: number, code: string, message: string): Reply {
  return { status, body: { error: { code, message } } };
}

/** Подменяет `fetch`: ответ по методу и пути без префикса и языка; запросы записываются. */
export function stubAuthApi(replies: Record<string, Reply>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (input: string, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const method = init?.method ?? "GET";
    calls.push({ method, path, body: JSON.parse(String(init?.body ?? "null")) });
    const reply = replies[`${method} ${path}`] ?? { status: 500 };
    return Promise.resolve(
      Response.json(reply.body ?? {}, { status: reply.status, headers: reply.headers }),
    );
  });
  return calls;
}

/**
 * Подменяет `matchMedia`: в тестовом DOM его нет, а вид кнопок входа через
 * сервисы зависит от ширины окна. `narrow` — экран телефона.
 */
export function stubScreen(narrow = false): void {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: narrow && query.includes("max-width"),
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}
