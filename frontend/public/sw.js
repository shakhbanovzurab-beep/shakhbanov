/**
 * Звонарь: сервис-воркер push-уведомлений shakhbanov.org.
 *
 * Здесь три обязанности и ни одной больше: показать пришедшее уведомление,
 * открыть материал по нажатию и сообщить серверу о смене подписки. Кэша и
 * перехвата запросов нет намеренно — сайт работает через сеть, и воркер,
 * подменяющий страницы, стал бы второй версией сайта, которую надо
 * сбрасывать при каждом выкате.
 *
 * Файл лежит в корне сайта, а не в сборке: область действия воркера — его
 * каталог, и только из корня он получает уведомления для всего сайта. Имя
 * файла неизменно: браузер узнаёт обновление воркера по тому же адресу.
 */

const API = "/api/v1";
const FALLBACK_URL = "/account?tab=notifications";
const ICON = "/logo-mail.png";

/** Сообщение сервера или пустое — показать что-то обязаны в любом случае. */
function readPayload(event) {
  if (!event.data) return {};
  try {
    const data = event.data.json();
    return data && typeof data === "object" ? data : {};
  } catch {
    return {};
  }
}

/**
 * Адрес перехода — только свой. Чужой адрес в сообщении означал бы, что
 * уведомление ведёт с сайта наружу, а этого сервер не делает никогда.
 */
function safeUrl(raw) {
  try {
    const url = new URL(typeof raw === "string" ? raw : FALLBACK_URL, self.location.origin);
    return url.origin === self.location.origin ? url.href : new URL(FALLBACK_URL, self.location.origin).href;
  } catch {
    return new URL(FALLBACK_URL, self.location.origin).href;
  }
}

self.addEventListener("install", () => {
  // Новая версия воркера не ждёт закрытия всех вкладок: состояния, которое
  // надо бы перенести, у него нет.
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
  const data = readPayload(event);
  const title = typeof data.title === "string" && data.title ? data.title : "shakhbanov.org";
  // Браузер требует показать уведомление на каждый push (`userVisibleOnly`):
  // молчаливый push он засчитывает как нарушение и отзывает подписку.
  event.waitUntil(
    self.registration.showNotification(title, {
      body: typeof data.body === "string" ? data.body : "",
      tag: typeof data.tag === "string" ? data.tag : undefined,
      icon: ICON,
      badge: ICON,
      lang: self.navigator.language,
      data: { url: safeUrl(data.url), id: typeof data.id === "string" ? data.id : null },
    }),
  );
});

/** Отмечает уведомление прочитанным; истёкшая сессия продлевается один раз. */
async function markRead(id) {
  const send = () =>
    fetch(`${API}/notifications/read`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids: [id] }),
    });
  try {
    const first = await send();
    if (first.status !== 401) return;
    const refreshed = await fetch(`${API}/auth/refresh`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    if (refreshed.ok) await send();
  } catch {
    // Отметка — удобство: непрочитанное останется в колокольчике.
  }
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const { url, id } = event.notification.data || {};
  const target = safeUrl(url);
  event.waitUntil(
    (async () => {
      if (id) await markRead(id);
      const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const same = windows.find((client) => client.url === target);
      if (same) return same.focus();
      const any = windows.find((client) => new URL(client.url).origin === self.location.origin);
      if (any && "navigate" in any) {
        await any.focus();
        return any.navigate(target);
      }
      return self.clients.openWindow(target);
    })(),
  );
});

/**
 * Браузер сменил подписку сам: истёк срок, служба доставки перевыпустила
 * ключи. Без этого обработчика сервер слал бы на мёртвый адрес, а читатель
 * узнал бы о поломке только по тишине.
 */
self.addEventListener("pushsubscriptionchange", (event) => {
  event.waitUntil(
    (async () => {
      const old = event.oldSubscription;
      if (!old) return;
      const fresh =
        event.newSubscription ||
        (await self.registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: old.options.applicationServerKey,
        }));
      await fetch(`${API}/notifications/push/renew`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ old_endpoint: old.endpoint, subscription: fresh.toJSON() }),
      });
    })().catch(() => undefined),
  );
});
