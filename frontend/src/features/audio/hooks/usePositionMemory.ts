"use client";

import { useCallback, useRef, type RefObject } from "react";

import { reportSegment, writePosition } from "../lib/position";

/** Как часто запоминать место в браузере, мс. */
const SAVE_LOCAL_MS = 5000;
/**
 * Как часто сообщать место серверу, мс.
 *
 * Реже локального сохранения на порядок, и намеренно. Запись в браузер
 * бесплатна, а отчёт — это запрос: на сорокаминутном руководстве отчёт раз в
 * пять секунд дал бы полтысячи запросов с одной вкладки и упёрся бы в
 * ограничение частоты. Точность при этом не нужна: серверная отметка
 * переносит место между устройствами, а не восстанавливает секунду.
 */
const REPORT_MS = 30_000;

/** Запоминает место: в браузере часто, на сервере редко. */
export function usePositionMemory(
  postId: string,
  segmentCount: number,
  elementRef: RefObject<HTMLAudioElement | null>,
  segmentRef: RefObject<number | null>,
) {
  const savedAt = useRef(0);
  const reportedAt = useRef(0);

  return useCallback(
    (force: boolean) => {
      const media = elementRef.current;
      if (media === null || segmentRef.current === null) return;
      const now = Date.now();
      if (force || now - savedAt.current >= SAVE_LOCAL_MS) {
        savedAt.current = now;
        writePosition(postId, segmentRef.current, media.currentTime * 1000);
      }
      if (force || now - reportedAt.current >= REPORT_MS) {
        reportedAt.current = now;
        reportSegment(postId, segmentRef.current, segmentCount);
      }
    },
    [segmentCount, postId, elementRef, segmentRef],
  );
}
