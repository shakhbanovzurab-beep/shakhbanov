"use client";

/**
 * Всё, что про push знает только браузер: поддержка, разрешение, воркер и
 * подписка. Сервер здесь не упоминается — это делает хук.
 */

/** Почему push на этом устройстве невозможен — или `null`, если возможен. */
export type Blocker = "unsupported" | "install" | null;

const WORKER = "/sw.js";

function isAppleMobile(): boolean {
  const { userAgent, maxTouchPoints } = navigator;
  // iPadOS притворяется настольным Mac; отличает его сенсорный экран.
  return /iPad|iPhone|iPod/.test(userAgent) || (/Macintosh/.test(userAgent) && maxTouchPoints > 1);
}

function isStandalone(): boolean {
  const legacy = (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return legacy || window.matchMedia("(display-mode: standalone)").matches;
}

/**
 * Что мешает push. На iPhone и iPad Push API есть только у приложения с
 * экрана «Домой» — в обычной вкладке Safari его нет вовсе, и честный ответ
 * там не «не поддерживается», а «установите».
 */
export function blocker(): Blocker {
  const capable =
    "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  if (capable && window.isSecureContext) return null;
  return isAppleMobile() && !isStandalone() ? "install" : "unsupported";
}

/** Текущая подписка этого браузера, если воркер уже зарегистрирован. */
export async function currentSubscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.getRegistration("/");
  return (await registration?.pushManager.getSubscription()) ?? null;
}

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4))
    .replaceAll("-", "+")
    .replaceAll("_", "/");
  const raw = atob(base64);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
  return bytes;
}

/**
 * Регистрирует воркер и оформляет подписку на открытый ключ сервера.
 *
 * Прежняя подписка на другой ключ (ключи VAPID сменили) не переиспользуется:
 * служба доставки отвергла бы каждую отправку. Её сначала снимают.
 */
export async function subscribe(publicKey: string): Promise<PushSubscription> {
  const registration = await navigator.serviceWorker.register(WORKER, { scope: "/" });
  await navigator.serviceWorker.ready;
  const key = keyBytes(publicKey);
  const existing = await registration.pushManager.getSubscription();
  if (existing) {
    const raw = existing.options.applicationServerKey;
    const current = raw === null ? null : new Uint8Array(raw);
    const same =
      current !== null &&
      current.length === key.length &&
      current.every((byte, index) => byte === key[index]);
    if (same) return existing;
    await existing.unsubscribe();
  }
  return registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
}
