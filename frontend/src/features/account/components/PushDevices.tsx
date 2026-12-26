"use client";

import { useCallback } from "react";

import type { PushDeviceApi } from "@/features/notifications/lib/usePushDevice";
import type { PushDevice } from "@/shared/api/account-types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDateTime } from "@/shared/lib/format";
import { useToast } from "@/shared/ui/Toaster";

/**
 * Устройства, на которые приходят push, — свёрнутой строкой.
 *
 * Список нужен редко: телефон потерян или ноутбук отдан, а открыть на нём
 * браузер, чтобы отписаться, уже нельзя. Поэтому он не занимает места, пока
 * его не раскрыли, а у каждой строки — когда устройство последний раз
 * приняло доставку: молчащее неделями узнаётся по дате, а не по названию.
 */
export function PushDevices({ push, locale }: { push: PushDeviceApi; locale: Locale }) {
  const t = getDictionary(locale);
  const notify = useToast();

  const removeAll = useCallback(async () => {
    if (await push.removeAll()) notify(t.pushAllRemoved);
  }, [notify, push, t.pushAllRemoved]);

  if (push.devices.length === 0) return null;

  return (
    <details className="border-t border-[var(--color-divider)] py-3">
      <summary className="cursor-pointer text-[14px] font-semibold">
        {t.pushDevices}: {push.devices.length}
      </summary>
      <ul className="m-0 mt-2 flex list-none flex-col p-0">
        {push.devices.map((device) => (
          <li key={device.id} className="flex flex-wrap items-center gap-3 py-2">
            <span className="min-w-0 flex-1">
              <span className="block text-[14px]">{device.device_label}</span>
              <span className="block text-[12.5px] opacity-64">{deliveryLine(device, t, locale)}</span>
            </span>
            <button
              type="button"
              onClick={() => void push.removeDevice(device.id)}
              disabled={push.isBusy}
              aria-label={`${t.pushRemoveDevice}: ${device.device_label}`}
              className="text-[13px] font-bold text-[var(--color-danger)] opacity-80 hover:opacity-100 disabled:opacity-45"
            >
              {t.pushRemoveDevice}
            </button>
          </li>
        ))}
      </ul>
      {push.devices.length > 1 ? (
        <button
          type="button"
          onClick={() => void removeAll()}
          disabled={push.isBusy}
          className="mt-1 text-[13px] font-bold opacity-70 hover:opacity-100 disabled:opacity-45"
        >
          {t.pushRemoveAll}
        </button>
      ) : null}
    </details>
  );
}

function deliveryLine(device: PushDevice, t: ReturnType<typeof getDictionary>, locale: Locale) {
  if (device.failures > 0) return t.pushDeviceFailing;
  if (!device.last_success_at) return t.pushNeverDelivered;
  return `${t.pushLastDelivered}: ${formatDateTime(device.last_success_at, locale)}`;
}
