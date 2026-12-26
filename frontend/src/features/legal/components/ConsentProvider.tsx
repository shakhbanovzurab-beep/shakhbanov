"use client";

import { createContext, use, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";

import {
  needsAnswer,
  readConsent,
  saveConsent,
  serverConsent,
  subscribeConsent,
  type ConsentRecord,
} from "../lib/consent-store";
import { activeCategories, type ConsentCategory, type TrackerConfig } from "../lib/trackers";

type ConsentContextValue = {
  state: {
    config: TrackerConfig;
    /** Категории с подключёнными сервисами; пусто — спрашивать не о чем. */
    active: ConsentCategory[];
    record: ConsentRecord | null;
    /** Читатель ещё не ответил по какой-то из активных категорий. */
    pending: boolean;
    settingsOpen: boolean;
  };
  actions: {
    /** Ответ по всем активным категориям: разрешены перечисленные. */
    choose: (granted: readonly ConsentCategory[]) => void;
    openSettings: () => void;
    closeSettings: () => void;
  };
};

const ConsentContext = createContext<ConsentContextValue | null>(null);

/**
 * Согласие на необязательные cookie: единственное место, которое знает, как
 * выбор хранится. Баннер, окно настроек, кнопка в подвале и загрузчик
 * счётчиков читают его отсюда и друг о друге не знают.
 */
export function ConsentProvider({ config, children }: { config: TrackerConfig; children: ReactNode }) {
  const record = useSyncExternalStore(subscribeConsent, readConsent, serverConsent);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const active = useMemo(() => activeCategories(config), [config]);
  // До гидратации запись неизвестна, и баннер не рисуется вовсе: сервер не
  // знает выбора и показал бы его тем, кто уже ответил.
  const hydrated = useSyncExternalStore(
    subscribeConsent,
    () => true,
    () => false,
  );

  const pending = hydrated && needsAnswer(record, active);

  // Значение собирается заново только при смене выбора или окна: контекст
  // читают подвал и плашка на каждой странице, и новый объект на каждую
  // отрисовку провайдера перерисовывал бы их без причины.
  const value = useMemo<ConsentContextValue>(
    () => ({
      state: { config, active, record, pending, settingsOpen },
      actions: {
        choose: (granted) => {
          saveConsent(active, granted);
          setSettingsOpen(false);
        },
        openSettings: () => setSettingsOpen(true),
        closeSettings: () => setSettingsOpen(false),
      },
    }),
    [config, active, record, pending, settingsOpen],
  );

  return <ConsentContext value={value}>{children}</ConsentContext>;
}

export function useConsent(): ConsentContextValue {
  const value = use(ConsentContext);
  if (!value) throw new Error("useConsent вне ConsentProvider");
  return value;
}
