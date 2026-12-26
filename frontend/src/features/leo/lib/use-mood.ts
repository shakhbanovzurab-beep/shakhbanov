"use client";

import { useEffect, useState } from "react";

import { fetchMood, MOOD_INTERVAL_MS } from "@/features/leo/lib/mood";
import type { Locale } from "@/shared/api/types";

/** Настроение Leo в шапке панели: подгружается, пока панель открыта. */

/**
 * Мысль Leo в шапке панели.
 *
 * Мысли спрашиваются только при открытой панели и только на видимой вкладке:
 * сервер считает отданную мысль показанной и второй раз её не пришлёт, поэтому
 * тратить их на закрытую шапку или на фоновую вкладку нельзя.
 */
export function useMood(locale: Locale, isOpen: boolean): string | null {
  const [mood, setMood] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return undefined;

    const controller = new AbortController();
    const think = async () => {
      if (document.visibilityState !== "visible") return;
      const text = await fetchMood(locale, controller.signal);
      if (text) setMood(text);
    };

    const wake = () => void think();
    void think();
    const timer = setInterval(wake, MOOD_INTERVAL_MS);
    document.addEventListener("visibilitychange", wake);
    return () => {
      controller.abort();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [isOpen, locale]);

  return mood;
}
