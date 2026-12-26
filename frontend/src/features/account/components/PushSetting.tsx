"use client";

import { useCallback } from "react";

import type { PushDeviceApi, PushStatus } from "@/features/notifications/lib/usePushDevice";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { useToast } from "@/shared/ui/Toaster";

import { Toggle } from "./SettingsControls";

type Words = ReturnType<typeof getDictionary>;

/** Пояснение под переключателем: что с push на этом устройстве и почему. */
const HINT: Record<PushStatus, keyof Words> = {
  checking: "pushStateChecking",
  unsupported: "pushUnsupported",
  install: "pushInstall",
  unavailable: "pushUnavailable",
  denied: "pushDenied",
  off: "pushStateOff",
  on: "pushStateOn",
};

/**
 * Push на этом устройстве — одной строкой, как соседние переключатели.
 *
 * Переключатель неактивен, когда нажатие ничего не изменит: браузер не
 * умеет push, push запрещён в его настройках или не настроен на сервере. В
 * этих случаях подпись объясняет, что делать, — это и есть ответ на вопрос
 * «почему не приходит». Разрешение браузер спрашивает только по нажатию.
 */
export function PushSetting({ push, locale }: { push: PushDeviceApi; locale: Locale }) {
  const t = getDictionary(locale);
  const notify = useToast();
  const { status, isBusy, notice } = push;
  const isOn = status === "on";

  const change = useCallback(
    async (next: boolean) => {
      if (next ? await push.enable() : await push.disable()) {
        notify(next ? t.pushEnabled : t.pushDisabled);
      }
    },
    [notify, push, t.pushDisabled, t.pushEnabled],
  );

  const test = useCallback(async () => {
    try {
      await push.test();
      notify(t.pushTestSent);
    } catch (caught) {
      notify(errorMessage(caught, t.pushFailed), "error");
    }
  }, [notify, push, t.pushFailed, t.pushTestSent]);

  return (
    <>
      <Toggle
        label={t.pushTitle}
        hint={t[HINT[status]]}
        value={isOn}
        disabled={isBusy || (status !== "on" && status !== "off")}
        onChange={(next) => void change(next)}
      />
      <p role="status" aria-live="polite" className="m-0 -mt-2 text-[13px] empty:hidden">
        {notice ? t[notice] : ""}
      </p>
      {isOn ? (
        <button
          type="button"
          onClick={() => void test()}
          disabled={isBusy}
          className="-mt-2 mb-3 self-start text-[13px] font-bold text-[var(--color-accent-700)] disabled:opacity-45"
        >
          {t.pushTest}
        </button>
      ) : null}
    </>
  );
}
