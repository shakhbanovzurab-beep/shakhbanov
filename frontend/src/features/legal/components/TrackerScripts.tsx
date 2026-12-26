"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import { isGranted } from "../lib/consent-store";
import { loadTracker, trackPageView, type ConsentedTrackerId } from "../lib/tracker-loaders";
import { trackerCategory, type TrackerId } from "../lib/trackers";
import { useConsent } from "./ConsentProvider";

/**
 * Загружает счётчики, на категорию которых читатель согласился, и сообщает
 * Метрике о переходах внутри сайта. Без согласия не делает ничего: ни
 * запроса, ни cookie, ни записи в хранилище.
 *
 * Переходы внутри сайта GA4 видит сам — по смене адреса в истории браузера
 * (расширенная статистика потока, «изменения истории браузера»), поэтому
 * отдельный просмотр в контейнер отсюда не отправляется: он посчитался бы
 * дважды.
 */
export function TrackerScripts() {
  const { state } = useConsent();
  const pathname = usePathname();
  const loaded = useRef(new Set<ConsentedTrackerId>());
  const previous = useRef<string | null>(null);

  const allowed = (Object.keys(state.config) as TrackerId[]).filter(
    (id): id is ConsentedTrackerId => {
      const category = trackerCategory(id);
      return category !== null && isGranted(state.record, category);
    },
  );
  const allowedKey = allowed.join(",");

  useEffect(() => {
    for (const id of allowedKey === "" ? [] : (allowedKey.split(",") as ConsentedTrackerId[])) {
      if (loaded.current.has(id)) continue;
      const key = state.config[id];
      if (key === undefined) continue;
      loaded.current.add(id);
      loadTracker(id, key);
    }
  }, [allowedKey, state.config]);

  const counter = state.config.metrika;
  const metrikaOn = allowed.includes("metrika");
  useEffect(() => {
    if (!metrikaOn || counter === undefined) return;
    const url = location.href;
    trackPageView(counter, url, previous.current ?? document.referrer);
    previous.current = url;
  }, [pathname, metrikaOn, counter]);

  return null;
}
