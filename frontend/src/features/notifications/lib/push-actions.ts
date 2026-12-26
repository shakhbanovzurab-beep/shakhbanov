"use client";

import {
  deletePushSubscription,
  fetchPushState,
  removeAllPushDevices,
  removePushDevice,
  savePushSubscription,
} from "@/features/notifications/api/push";
import { currentSubscription, subscribe } from "@/features/notifications/lib/push-browser";
import type { PushState } from "@/shared/api/account-types";

/**
 * Действия с push, где браузер и сервер должны сойтись: каждое возвращает
 * итог, а не меняет состояние само. Раскладывает итог по состоянию хук —
 * так действия проверяются без React, а хук не прячет сеть внутри
 * обновлений состояния.
 */

/** Что мешает push по ответу браузера или сервера. */
export type PushRefusal = "denied" | "unavailable" | "dismissed";

export type PushOutcome =
  | { kind: "state"; state: PushState; subscribed: boolean }
  | { kind: "refused"; reason: PushRefusal };

/**
 * Сверяет подписку браузера с сервером.
 *
 * Подписка, которую браузер помнит, а сервер нет (устройство отключили из
 * списка на другом устройстве или завершили все сеансы), снимается и здесь:
 * молча подписывать её обратно значило бы отменить решение читателя.
 */
export async function reconcile(signal?: AbortSignal): Promise<PushOutcome> {
  const subscription = await currentSubscription();
  const state = await fetchPushState(subscription?.endpoint ?? null, signal);
  if (subscription && !state.this_device) await subscription.unsubscribe();
  return { kind: "state", state, subscribed: Boolean(subscription && state.this_device) };
}

/**
 * Включает push на этом браузере. Разрешение спрашивается здесь и только
 * здесь — то есть по нажатию кнопки: запрос при открытии страницы браузеры
 * наказывают, а отказ, данный по привычке, потом не отзовёшь.
 */
export async function turnOn(): Promise<PushOutcome> {
  const permission = await Notification.requestPermission();
  if (permission === "denied") return { kind: "refused", reason: "denied" };
  if (permission !== "granted") return { kind: "refused", reason: "dismissed" };
  const state = await fetchPushState(null);
  if (!state.enabled || !state.public_key) return { kind: "refused", reason: "unavailable" };
  const subscription = await subscribe(state.public_key);
  const saved = await savePushSubscription(subscription.toJSON());
  return { kind: "state", state: saved, subscribed: true };
}

/** Выключает push на этом браузере: и у службы доставки, и на сервере. */
export async function turnOff(): Promise<PushOutcome> {
  const subscription = await currentSubscription();
  if (!subscription) return reconcile();
  const { endpoint } = subscription;
  await subscription.unsubscribe();
  return { kind: "state", state: await deletePushSubscription(endpoint), subscribed: false };
}

/** Отключает устройство из списка; им могло оказаться и это. */
export async function dropDevice(id: string): Promise<PushOutcome> {
  await removePushDevice(id);
  return reconcile();
}

/** Выключает push на всех устройствах читателя разом. */
export async function dropAll(): Promise<PushOutcome> {
  const subscription = await currentSubscription();
  await subscription?.unsubscribe();
  return { kind: "state", state: await removeAllPushDevices(), subscribed: false };
}

/**
 * Забывает этот браузер перед выходом из аккаунта.
 *
 * Иначе общий компьютер продолжал бы показывать на экране чужие ответы:
 * подписка принадлежит браузеру, а не сеансу. Ошибка здесь не мешает выходу —
 * сервер всё равно перестанет слать на устройство после смены владельца.
 */
export async function forgetThisDevice(): Promise<void> {
  if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;
  try {
    const subscription = await currentSubscription();
    if (!subscription) return;
    const { endpoint } = subscription;
    await subscription.unsubscribe();
    await deletePushSubscription(endpoint);
  } catch {
    // Выход важнее уборки: см. выше.
  }
}
