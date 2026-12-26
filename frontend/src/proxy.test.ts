import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RedirectRule } from "@/shared/lib/redirects";
import { THEME_SCRIPT_HASH } from "@/shared/lib/theme-script";

/** Правила переезда подменяются: их источник проверяется своим тестом. */
const rules = new Map<string, RedirectRule>();

vi.mock("@/shared/lib/redirects", async () => {
  const actual = await vi.importActual<typeof import("@/shared/lib/redirects")>(
    "@/shared/lib/redirects",
  );
  return {
    ...actual,
    findRedirect: async (pathname: string) => rules.get(actual.normalizePath(pathname)) ?? null,
  };
});

function request(path: string): NextRequest {
  return new NextRequest(new URL(path, "https://shakhbanov.org"));
}

async function proxy(path: string) {
  // Каждый вызов берёт свежий модуль: `adminPath()` читает окружение, и
  // подменённое значение должно доезжать до уже загруженного кода.
  const loaded = await import("./proxy");
  return loaded.proxy(request(path));
}

/**
 * Порядок правил в proxy — это не стиль, а требование: цепочка из двух
 * переходов запрещена стандартом проекта, а поисковик, прошедший её, теряет
 * часть накопленного веса ссылки. Поэтому каждый случай ниже проверяет, что
 * ответ приходит **за один** переход.
 */
describe("proxy", () => {
  beforeEach(() => {
    rules.clear();
    vi.resetModules();
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("ведёт со старого адреса на новый одним переходом", async () => {
    rules.set("/gradientnyy-spusk", {
      old_path: "/gradientnyy-spusk",
      new_path: "/blog/gradient-descent",
      status: 301,
    });

    const response = await proxy("/gradientnyy-spusk/");
    expect(response.status).toBe(301);
    // Именно новый адрес, а не промежуточная форма без слэша.
    expect(response.headers.get("Location")).toBe(
      "https://shakhbanov.org/blog/gradient-descent",
    );
  });

  it("не переносит строку запроса на новый адрес", async () => {
    rules.set("/old", { old_path: "/old", new_path: "/blog/new", status: 301 });
    const response = await proxy("/old?utm_source=mail");
    expect(response.headers.get("Location")).toBe("https://shakhbanov.org/blog/new");
  });

  it("отвечает 410 там, где эквивалента нет", async () => {
    rules.set("/dead", { old_path: "/dead", new_path: null, status: 410 });
    expect((await proxy("/dead")).status).toBe(410);
  });

  it("снимает слэш на конце сам, кодом 308", async () => {
    const response = await proxy("/blog/");
    expect(response.status).toBe(308);
    expect(response.headers.get("Location")).toBe("https://shakhbanov.org/blog");
  });

  it("не зацикливается на корне", async () => {
    const response = await proxy("/");
    expect(response.headers.get("Location")).toBeNull();
  });

  it("приводит регистр слага одним постоянным переходом", async () => {
    const response = await proxy("/blog/Gradient-Descent");
    expect(response.status).toBe(301);
    expect(response.headers.get("Location")).toBe(
      "https://shakhbanov.org/blog/gradient-descent",
    );
  });

  it("правит регистр и слэш вместе, не двумя переходами", async () => {
    const response = await proxy("/blog/Gradient-Descent/");
    expect(response.status).toBe(308);
    expect(response.headers.get("Location")).toBe(
      "https://shakhbanov.org/blog/gradient-descent",
    );
  });

  it("не трогает регистр вне разделов со слагами", async () => {
    const response = await proxy("/Account");
    expect(response.headers.get("Location")).toBeNull();
  });

  it("закрывает прямой /admin, когда настроен секретный путь", async () => {
    vi.stubEnv("ADMIN_PATH", "/tайный-путь");
    const response = await proxy("/admin/posts");
    expect(response.headers.get("x-middleware-rewrite")).toContain("/404-not-found");
  });

  it("отдаёт админку по секретному пути", async () => {
    vi.stubEnv("ADMIN_PATH", "/secret-desk");
    const response = await proxy("/secret-desk/posts");
    expect(response.headers.get("x-middleware-rewrite")).toContain("/admin/posts");
  });

  it.each(["", "   ", "/"])("оставляет /admin открытым при ADMIN_PATH=%j", async (value) => {
    // Пустое значение означает «не настроено». Прежняя обработка закрывала при
    // нём прямой /admin как секретный, не открывая взамен ничего.
    vi.stubEnv("ADMIN_PATH", value);
    const response = await proxy("/admin");
    expect(response.headers.get("x-middleware-rewrite")).toBeNull();
  });
});

/**
 * Политика содержимого держится на одноразовом числе. Если оно повторится
 * между запросами или пропадёт из заголовка, вернётся ровно та дыра, ради
 * которой политику переписывали.
 */
describe("политика содержимого", () => {
  beforeEach(() => {
    rules.clear();
    vi.resetModules();
  });

  it("выдаёт число и запрещает inline-скрипты", async () => {
    const csp = (await proxy("/blog")).headers.get("Content-Security-Policy") ?? "";
    expect(csp).toMatch(/script-src [^;]*'nonce-[a-f0-9]{32}'/);
    expect(csp).toContain("'strict-dynamic'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("base-uri 'self'");
    expect(csp).toContain("form-action 'self'");
  });

  it("разрешает скрипт темы отпечатком, а не числом", async () => {
    // Отпечаток нужен, чтобы скрипт темы не требовал числа из заголовка: ради
    // числа макет читал `headers()`, и это ломало отрисовку 404.
    const csp = (await proxy("/blog")).headers.get("Content-Security-Policy") ?? "";
    expect(csp).toContain(`'${THEME_SCRIPT_HASH}'`);
  });

  it("не разрешает inline-скрипты через script-src", async () => {
    const csp = (await proxy("/blog")).headers.get("Content-Security-Policy") ?? "";
    const scriptSrc = csp.split("; ").find((part) => part.startsWith("script-src")) ?? "";
    expect(scriptSrc).not.toContain("unsafe-inline");
  });

  it("разрешает звук с хранилища и не разрешает туда ходить запросом", async () => {
    // Дорожка лежит на CDN, и без `media-src` её резал бы `default-src
    // 'self'` — молча: элемент `audio` об отказе не сообщает ничем, кроме
    // записи в консоли, и кнопка «Слушать» просто не начинала бы играть.
    //
    // В `connect-src` хранилища при этом нет и быть не должно: лента меток
    // отдаётся своим API именно затем, чтобы не зависеть от CORS на чужом
    // домене.
    const csp = (await proxy("/blog")).headers.get("Content-Security-Policy") ?? "";
    const part = (name: string) => csp.split("; ").find((item) => item.startsWith(name)) ?? "";
    expect(part("media-src")).toContain("https://cdn.shakhbanov.org");
    expect(part("connect-src")).not.toContain("cdn.shakhbanov.org");
  });

  it("пускает фреймы фирменных кнопок входа и не трогает страницу токена Яндекса", async () => {
    // Кнопки Яндекс ID и VK ID рисуются во фреймах провайдеров; без этих
    // хостов на месте кнопки было бы пустое место. Страница `/oauth/yandex`
    // отдаёт свою политику сама, и общая не должна её перекрывать.
    const csp = (await proxy("/auth")).headers.get("Content-Security-Policy") ?? "";
    const part = (name: string) => csp.split("; ").find((item) => item.startsWith(name)) ?? "";
    for (const host of ["https://autofill.yandex.ru", "https://id.vk.ru"]) {
      expect(part("frame-src")).toContain(host);
      expect(part("connect-src")).toContain(host);
    }
    expect((await proxy("/oauth/yandex")).headers.get("Content-Security-Policy")).toBeNull();
  });

  it("даёт разное число на каждый запрос", async () => {
    const nonce = async () =>
      /'nonce-([a-f0-9]+)'/.exec(
        (await proxy("/blog")).headers.get("Content-Security-Policy") ?? "",
      )?.[1];
    expect(await nonce()).not.toBe(await nonce());
  });

  it("передаёт число в отрисовку заголовком запроса", async () => {
    const response = await proxy("/blog");
    const forwarded = response.headers.get("x-middleware-request-x-nonce");
    const csp = response.headers.get("Content-Security-Policy") ?? "";
    expect(forwarded).toBeTruthy();
    expect(csp).toContain(`'nonce-${forwarded}'`);
  });
});

/**
 * Язык — это адрес (D-04): заголовок `x-locale` ставит только прокси,
 * разобрав префикс `/en`. Подложенный снаружи заголовок срезается, иначе
 * русский адрес отрисовался бы по-английски, и кэш раздал бы такой ответ
 * всем читателям.
 */
describe("язык запроса", () => {
  beforeEach(() => {
    rules.clear();
    vi.resetModules();
    vi.stubEnv("NEXT_PUBLIC_ENABLED_LOCALES", "ru,en");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  async function spoofed(path: string) {
    const loaded = await import("./proxy");
    const headers = new Headers({ "x-locale": "en" });
    return loaded.proxy(new NextRequest(new URL(path, "https://shakhbanov.org"), { headers }));
  }

  it("срезает подложенный x-locale на русском адресе", async () => {
    const response = await spoofed("/blog/ponyatie-vektora");
    expect(response.headers.get("x-middleware-request-x-locale")).toBeNull();
    expect(response.headers.get("x-middleware-override-headers") ?? "").not.toContain("x-locale");
  });

  it("ставит язык сам по префиксу /en", async () => {
    const response = await spoofed("/en/blog/what-is-a-vector");
    expect(response.headers.get("x-middleware-request-x-locale")).toBe("en");
    expect(response.headers.get("x-middleware-rewrite")).toContain("/blog/what-is-a-vector");
  });
});
