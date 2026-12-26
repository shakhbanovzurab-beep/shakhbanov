"use client";

import { useEffect, type Dispatch, type RefObject, type SetStateAction } from "react";

import type { PlayerStatus } from "../lib/player";
import { clearPosition } from "../lib/position";

/** Состояния элемента `audio` переходят в состояние панели. */
export function useElementEvents(
  postId: string,
  elementRef: RefObject<HTMLAudioElement | null>,
  pendingSeekRef: RefObject<number | null>,
  paint: () => void,
  setDuration: (seconds: number) => void,
  setStatus: Dispatch<SetStateAction<PlayerStatus>>,
) {
  // --- Состояния элемента ---
  useEffect(() => {
    const media = elementRef.current;
    if (media === null) return;

    const onMeta = () => {
      if (Number.isFinite(media.duration)) setDuration(media.duration);
      if (pendingSeekRef.current !== null) {
        media.currentTime = pendingSeekRef.current;
        pendingSeekRef.current = null;
      }
      paint();
    };
    const onPlaying = () => setStatus("playing");
    const onWaiting = () => setStatus("loading");
    const onPause = () => setStatus((was) => (was === "ended" ? was : "paused"));
    const onEnded = () => {
      setStatus("ended");
      clearPosition(postId);
    };
    const onError = () => setStatus("error");

    media.addEventListener("loadedmetadata", onMeta);
    media.addEventListener("playing", onPlaying);
    media.addEventListener("waiting", onWaiting);
    media.addEventListener("pause", onPause);
    media.addEventListener("ended", onEnded);
    media.addEventListener("error", onError);
    return () => {
      media.removeEventListener("loadedmetadata", onMeta);
      media.removeEventListener("playing", onPlaying);
      media.removeEventListener("waiting", onWaiting);
      media.removeEventListener("pause", onPause);
      media.removeEventListener("ended", onEnded);
      media.removeEventListener("error", onError);
    };
  }, [paint, postId, elementRef, pendingSeekRef, setDuration, setStatus]);
}
