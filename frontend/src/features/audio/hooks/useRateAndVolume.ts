"use client";

import { useCallback, useState, type RefObject } from "react";

import { nextRate, RATE_KEY } from "../lib/player";

/** Скорость и громкость: состояние панели и сам элемент меняются вместе. */
export function useRateAndVolume(elementRef: RefObject<HTMLAudioElement | null>) {
  const [rate, setRateState] = useState(1);
  const [volume, setVolumeState] = useState(1);
  const [muted, setMuted] = useState(false);

  const setRate = useCallback((next: number) => {
    const media = elementRef.current;
    if (media === null) return;
    media.playbackRate = next;
    setRateState(next);
    try {
      window.localStorage.setItem(RATE_KEY, String(next));
    } catch {
      // Скорость не переживёт вкладку — на воспроизведение это не влияет.
    }
  }, [elementRef]);

  const cycleRate = useCallback(() => setRate(nextRate(rate)), [rate, setRate]);

  const setVolume = useCallback((next: number) => {
    const media = elementRef.current;
    if (media === null) return;
    media.volume = next;
    media.muted = next === 0;
    setVolumeState(next);
    setMuted(next === 0);
  }, [elementRef]);

  const toggleMuted = useCallback(() => {
    const media = elementRef.current;
    if (media === null) return;
    media.muted = !media.muted;
    setMuted(media.muted);
  }, [elementRef]);

  return { rate, setRateState, volume, muted, setRate, cycleRate, setVolume, toggleMuted };
}
