"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { sendPushTest } from "@/features/notifications/api/push";
import {
  dropAll,
  dropDevice,
  reconcile,
  turnOff,
  turnOn,
  type PushOutcome,
} from "@/features/notifications/lib/push-actions";
import { blocker, currentSubscription } from "@/features/notifications/lib/push-browser";
import type { PushDevice, PushState } from "@/shared/api/account-types";

/**
 * Состояние push на этом устройстве — одно из взаимоисключающих.
 *
 * `install` — отдельно от `unsupported`: на iPhone push есть, но только у
 * приложения с экрана «Домой», и читателю нужен совет, а не отказ.
 */
export type PushStatus =
  | "checking"
  | "unsupported"
  | "install"
  | "unavailable"
  | "denied"
  | "off"
  | "on";

/** Чем закончилось последнее действие читателя — ключ словаря или ничего. */
export type PushNotice = "pushDismissed" | "pushFailed" | null;

export type PushDeviceApi = {
  status: PushStatus;
  devices: PushDevice[];
  isBusy: boolean;
  notice: PushNotice;
  /** Истина, если push на этом браузере включился; у остальных — если действие прошло. */
  enable: () => Promise<boolean>;
  disable: () => Promise<boolean>;
  /** Проверочное сообщение; отказ сервера пробрасывается — его показывает вызывающий. */
  test: () => Promise<void>;
  removeDevice: (id: string) => Promise<boolean>;
  removeAll: () => Promise<boolean>;
};

function never(): () => void {
  return () => undefined;
}

function unknownOnServer(): null {
  return null;
}

function statusOf(state: PushState, subscribed: boolean): PushStatus {
  if (!state.enabled) return "unavailable";
  if (Notification.permission === "denied") return "denied";
  return subscribed && state.this_device ? "on" : "off";
}

/**
 * Подписка этого браузера: проверка, включение, выключение и список устройств.
 *
 * Сеть и браузер — в `push-actions`; здесь только раскладка их итога по
 * состоянию, общему для панели и списка устройств.
 */
export function usePushDevice(): PushDeviceApi {
  const [status, setStatus] = useState<PushStatus>("checking");
  const [devices, setDevices] = useState<PushDevice[]>([]);
  const [isBusy, setBusy] = useState(false);
  const [notice, setNotice] = useState<PushNotice>(null);

  const settle = useCallback((outcome: PushOutcome) => {
    if (outcome.kind === "state") {
      setDevices(outcome.state.devices);
      setStatus(statusOf(outcome.state, outcome.subscribed));
      return outcome.subscribed;
    }
    if (outcome.reason === "dismissed") setNotice("pushDismissed");
    else setStatus(outcome.reason);
    return false;
  }, []);

  // Поддержку знает только браузер, и меняться она не может: подписка на
  // изменения пустая, а на сервере ответ — «ещё не знаем».
  const blocked = useSyncExternalStore(never, blocker, unknownOnServer);

  useEffect(() => {
    if (blocker() !== null) return undefined;
    const controller = new AbortController();
    reconcile(controller.signal)
      .then((outcome) => {
        if (!controller.signal.aborted) settle(outcome);
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus("off");
      });
    return () => controller.abort();
  }, [settle]);

  /**
   * Действие читателя: занятость, сброс прежнего сообщения и отказ вслух.
   * Возвращает, подписан ли браузер после действия, или `null` при сбое.
   */
  const act = useCallback(
    async (task: () => Promise<PushOutcome>): Promise<boolean | null> => {
      setBusy(true);
      setNotice(null);
      try {
        return settle(await task());
      } catch {
        setNotice("pushFailed");
        return null;
      } finally {
        setBusy(false);
      }
    },
    [settle],
  );

  const enable = useCallback(async () => (await act(turnOn)) === true, [act]);
  const disable = useCallback(async () => (await act(turnOff)) === false, [act]);
  const removeDevice = useCallback(
    async (id: string) => (await act(() => dropDevice(id))) !== null,
    [act],
  );
  const removeAll = useCallback(async () => (await act(dropAll)) === false, [act]);

  const test = useCallback(async () => {
    const subscription = await currentSubscription();
    if (subscription) await sendPushTest(subscription.endpoint);
  }, []);

  return {
    status: blocked ?? status,
    devices,
    isBusy,
    notice,
    enable,
    disable,
    test,
    removeDevice,
    removeAll,
  };
}
