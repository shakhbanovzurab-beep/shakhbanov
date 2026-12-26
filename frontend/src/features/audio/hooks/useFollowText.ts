"use client";

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

import { scrollToSegment, type SegmentIndex } from "../lib/segments";

/**
 * Слежение текста за голосом.
 *
 * Включено, пока читатель не взялся прокручивать сам; кнопка панели включает
 * его обратно и сразу подводит текст к звучащей фразе.
 */
export function useFollowText(indexRef: RefObject<SegmentIndex>, segmentRef: RefObject<number | null>) {
  const followRef = useRef(true);
  const [following, setFollowing] = useState(true);

  // --- Прокрутка руками отключает слежение ---
  useEffect(() => {
    const drop = () => {
      if (!followRef.current) return;
      followRef.current = false;
      setFollowing(false);
    };
    // Только настоящий ввод. Событие `scroll` приходит и от нашей же
    // прокрутки к текущей фразе, и отличить их по нему нельзя; колесо и
    // палец приходят только от читателя.
    window.addEventListener("wheel", drop, { passive: true });
    window.addEventListener("touchmove", drop, { passive: true });
    return () => {
      window.removeEventListener("wheel", drop);
      window.removeEventListener("touchmove", drop);
    };
  }, []);

  const setFollow = useCallback((next: boolean) => {
    followRef.current = next;
    setFollowing(next);
    if (next && segmentRef.current !== null) scrollToSegment(indexRef.current, segmentRef.current);
  }, [indexRef, segmentRef]);

  return { followRef, following, setFollow };
}
