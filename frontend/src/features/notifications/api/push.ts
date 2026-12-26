"use client";

import { api } from "@/shared/api/browser";
import type { PushState } from "@/shared/api/account-types";

/**
 * Обращения к API push. Адрес подписки всегда едет телом POST, а не строкой
 * запроса: строка оседает в журналах прокси, а адрес — постоянный
 * идентификатор браузера.
 */

export const fetchPushState = (endpoint: string | null, signal?: AbortSignal) =>
  api<PushState>("/notifications/push/state", { method: "POST", body: { endpoint }, signal });

export const savePushSubscription = (subscription: PushSubscriptionJSON) =>
  api<PushState>("/notifications/push/subscriptions", { method: "POST", body: subscription });

export const deletePushSubscription = (endpoint: string) =>
  api<PushState>("/notifications/push/unsubscribe", { method: "POST", body: { endpoint } });

export const removePushDevice = (id: string) =>
  api<PushState>(`/notifications/push/subscriptions/${id}`, { method: "DELETE" });

export const removeAllPushDevices = () =>
  api<PushState>("/notifications/push/subscriptions", { method: "DELETE" });

export const sendPushTest = (endpoint: string) =>
  api<void>("/notifications/push/test", { method: "POST", body: { endpoint } });
