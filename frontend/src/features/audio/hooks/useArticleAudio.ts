"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { PostAudio } from "@/shared/api/types";

import { segmentAt, timeOfSegment, type Cues } from "../lib/cues";
import {
  clockText,
  type AudioActions,
  type AudioHandle,
  type AudioState,
  type NowPlaying,
  type PlayerStatus,
} from "../lib/player";
import { clearPosition } from "../lib/position";
import { isSegmentVisible, moveHighlight, scrollToSegment, type SegmentIndex } from "../lib/segments";

import { useColumnPlacement } from "./useColumnPlacement";
import { useElementEvents } from "./useElementEvents";
import { useFollowText } from "./useFollowText";
import { useMediaSession } from "./useMediaSession";
import { usePositionMemory } from "./usePositionMemory";
import { useRateAndVolume } from "./useRateAndVolume";
import { useSegmentClicks } from "./useSegmentClicks";
import { useStartListening } from "./useStartListening";

/** Дочитанным считается материал, доигранный почти до конца. */
const COMPLETE_RATIO = 0.99;

/**
 * Движок прослушивания статьи.
 *
 * Главное решение — что во время воспроизведения React не перерисовывает
 * ничего. Положение, подсветка фразы и счётчик времени меняются напрямую в
 * DOM из кадра отрисовки; состояние React хранит только то, что меняется от
 * действий читателя: play/pause, скорость, громкость, слежение за текстом.
 *
 * Причина не в вкусах, а в длине статей. Руководство по развёртыванию — это
 * полтысячи помеченных фраз, и перерисовка дерева на каждой смене фразы
 * означала бы подёргивания ровно тогда, когда читатель одновременно
 * прокручивает текст.
 *
 * Второе решение — что положение берётся у самого элемента `audio`, а не у
 * собственного таймера. `currentTime` измеряется во времени дорожки, в том
 * же, в каком записаны метки, и на него не влияет ни скорость
 * воспроизведения, ни буферизация, ни то, что вкладка была в фоне. Именно
 * здесь заводится рассинхронизация в самодельных проигрывателях, и здесь её
 * нет по устройству.
 */
export function useArticleAudio(
  postId: string,
  audio: PostAudio,
  playing: NowPlaying,
): AudioHandle {
  const element = useRef<HTMLAudioElement>(null);
  const clock = useRef<HTMLSpanElement>(null);
  const scrubber = useRef<HTMLInputElement>(null);

  const cues = useRef<Cues | null>(null);
  const index = useRef<SegmentIndex>({ byOrdinal: new Map(), ordered: [] });
  const segment = useRef<number | null>(null);
  const frame = useRef(0);
  const dragging = useRef(false);
  const shownSecond = useRef(-1);
  /** Место, которое надо занять, как только придут метаданные дорожки. */
  const pendingSeek = useRef<number | null>(null);

  const [status, setStatus] = useState<PlayerStatus>("idle");
  const { rate, setRateState, volume, muted, setRate, cycleRate, setVolume, toggleMuted } =
    useRateAndVolume(element);
  const { followRef, following, setFollow } = useFollowText(index, segment);
  const [durationSeconds, setDuration] = useState(audio.duration_seconds);

  /** Переносит подсветку и, если читатель не возражает, подводит к ней текст. */
  const showSegment = useCallback((next: number) => {
    if (segment.current === next) return;
    moveHighlight(index.current, segment.current, next);
    segment.current = next;
    // Видимость проверяется только на смене фразы: `getBoundingClientRect`
    // в каждом кадре — это принудительный пересчёт вёрстки шестьдесят раз в
    // секунду на странице, которую в этот же момент прокручивают.
    if (followRef.current && !isSegmentVisible(index.current, next)) {
      scrollToSegment(index.current, next);
    }
  }, [followRef]);

  /** Обновляет всё, что показывает положение: полоса, часы, ползунок, фраза. */
  const paint = useCallback(() => {
    const media = element.current;
    if (media === null) return;
    const length = media.duration || durationSeconds || 0;
    const at = media.currentTime;
    const track = scrubber.current;

    if (track !== null && length > 0 && !dragging.current) {
      // Заливка — свойством, положение бегунка — значением. Свойство пишется
      // в каждом кадре и потому точное; значение округлено до секунды, и на
      // получасовой дорожке это треть пикселя.
      track.style.setProperty("--played", `${Math.min(100, (at / length) * 100)}%`);
      track.value = String(Math.round(at));
    }
    const second = Math.floor(at);
    if (second !== shownSecond.current) {
      shownSecond.current = second;
      if (clock.current !== null) clock.current.textContent = clockText(at);
      track?.setAttribute("aria-valuetext", clockText(at));
    }
    if (cues.current !== null) showSegment(segmentAt(cues.current, at * 1000));
  }, [durationSeconds, showSegment]);

  const remember = usePositionMemory(postId, audio.segment_count, element, segment);

  useStartListening(postId, audio.cues_url, {
    elementRef: element,
    cuesRef: cues,
    indexRef: index,
    segmentRef: segment,
    pendingSeekRef: pendingSeek,
    setRateState,
    setStatus,
  });
  useColumnPlacement();

  // --- Кадр отрисовки: идёт только пока звучит ---
  useEffect(() => {
    if (status !== "playing") return;
    const tick = () => {
      paint();
      remember(false);
      frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame.current);
  }, [paint, remember, status]);

  useElementEvents(postId, element, pendingSeek, paint, setDuration, setStatus);

  const seekTo = useCallback(
    (seconds: number) => {
      const media = element.current;
      if (media === null) return;
      media.currentTime = Math.max(0, Math.min(seconds, media.duration || durationSeconds));
      paint();
      remember(false);
    },
    [durationSeconds, paint, remember],
  );

  useSegmentClicks(cues, element, seekTo);

  const toggle = useCallback(() => {
    const media = element.current;
    if (media === null) return;
    if (media.paused) {
      setStatus("loading");
      void media.play().catch(() => setStatus("error"));
    } else {
      media.pause();
      remember(true);
    }
  }, [remember]);

  const nudge = useCallback(
    (seconds: number) => seekTo((element.current?.currentTime ?? 0) + seconds),
    [seekTo],
  );

  const stepSegment = useCallback(
    (delta: number) => {
      const list = cues.current;
      if (list === null) return;
      const at = segment.current ?? 0;
      seekTo(timeOfSegment(list, Math.max(0, Math.min(at + delta, list.starts.length - 1))));
    },
    [seekTo],
  );

  const beginScrub = useCallback(() => {
    dragging.current = true;
  }, []);

  const endScrub = useCallback(() => {
    dragging.current = false;
    remember(true);
  }, [remember]);

  useMediaSession(element, playing, status, rate, durationSeconds, seekTo, stepSegment);

  // --- Уход со страницы: место не теряется ---
  useEffect(() => {
    const save = () => {
      const media = element.current;
      if (media === null) return;
      if (media.duration > 0 && media.currentTime / media.duration >= COMPLETE_RATIO) {
        clearPosition(postId);
        return;
      }
      remember(true);
    };
    window.addEventListener("pagehide", save);
    return () => {
      window.removeEventListener("pagehide", save);
      save();
    };
  }, [postId, remember]);

  // Набор действий собирается один раз. Новый объект на каждую отрисовку
  // означал бы, что подписка на клавиатуру снимается и ставится заново при
  // каждом изменении громкости, — то есть ровно тогда, когда её трогать
  // незачем.
  const actions = useMemo<AudioActions>(
    () => ({
      toggle,
      seekTo,
      nudge,
      stepSegment,
      setRate,
      cycleRate,
      setVolume,
      toggleMuted,
      setFollow,
      beginScrub,
      endScrub,
    }),
    [
      beginScrub,
      cycleRate,
      endScrub,
      nudge,
      seekTo,
      setFollow,
      setRate,
      setVolume,
      stepSegment,
      toggle,
      toggleMuted,
    ],
  );

  const state = useMemo<AudioState>(
    () => ({ status, rate, volume, muted, follow: following, durationSeconds }),
    [durationSeconds, following, muted, rate, status, volume],
  );

  return {
    state,
    actions,
    elementRef: element,
    clockRef: clock,
    scrubberRef: scrubber,
  };
}
