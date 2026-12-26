"use client";

import { useEffect, type RefObject } from "react";

import type { Cues } from "../lib/cues";
import { timeOfSegment } from "../lib/cues";
import { ARTICLE_SELECTOR, segmentOfEvent } from "../lib/segments";

/** Щелчок по фразе статьи перематывает к ней и пускает звук. */
export function useSegmentClicks(
  cuesRef: RefObject<Cues | null>,
  elementRef: RefObject<HTMLAudioElement | null>,
  seekTo: (seconds: number) => void,
) {
  // --- Щелчок по фразе перематывает к ней ---
  useEffect(() => {
    const root = document.querySelector(ARTICLE_SELECTOR);
    if (root === null) return;

    const onClick = (event: Event) => {
      // Выделение текста щелчком не является: читатель копирует цитату, а не
      // просит перемотать.
      if ((window.getSelection()?.toString().length ?? 0) > 0) return;
      const ordinal = segmentOfEvent(event.target);
      if (ordinal === null || cuesRef.current === null) return;
      seekTo(timeOfSegment(cuesRef.current, ordinal));
      void elementRef.current?.play();
    };
    root.addEventListener("click", onClick);
    return () => root.removeEventListener("click", onClick);
  }, [seekTo, cuesRef, elementRef]);
}
