"use client";

import { useEffect, type RefObject } from "react";

import { FORWARD_SECONDS, REWIND_SECONDS, type NowPlaying, type PlayerStatus } from "../lib/player";

/** Экран блокировки и кнопки наушников. */
export function useMediaSession(
  elementRef: RefObject<HTMLAudioElement | null>,
  playing: NowPlaying,
  status: PlayerStatus,
  rate: number,
  durationSeconds: number,
  seekTo: (seconds: number) => void,
  stepSegment: (delta: number) => void,
) {
  // --- Экран блокировки и наушники ---
  //
  // Слушают статью, убрав телефон в карман, и всё это время системный экран
  // показывает то, что ему сказали: без этого блока — пустую плашку с именем
  // сайта из адресной строки, а кнопки на наушниках не делают ничего.
  //
  // Обложка растровая и квадратная: экран блокировки не берёт вектор, а
  // неквадратную картинку обрезает по своему усмотрению.
  useEffect(() => {
    const media = elementRef.current;
    const session = navigator.mediaSession;
    if (media === null || session === undefined) return;

    session.metadata = new MediaMetadata({
      title: playing.title,
      artist: playing.author,
      album: playing.site,
      // Абсолютный адрес: iOS относительный в метаданных не разрешает и
      // рисует на экране блокировки серый прямоугольник вместо обложки.
      artwork: [
        { src: new URL(playing.cover, location.origin).href, sizes: "512x512", type: "image/png" },
      ],
    });

    const handlers: [MediaSessionAction, MediaSessionActionHandler][] = [
      ["play", () => void media.play()],
      ["pause", () => media.pause()],
      ["seekbackward", () => seekTo(media.currentTime - REWIND_SECONDS)],
      ["seekforward", () => seekTo(media.currentTime + FORWARD_SECONDS)],
      // Кнопки «предыдущий» и «следующий» на наушниках — это шаг по фразам:
      // трек здесь один, и перелистывать нечего, а по тексту — есть.
      ["previoustrack", () => stepSegment(-1)],
      ["nexttrack", () => stepSegment(1)],
      ["seekto", (details) => {
        if (details.seekTime !== undefined) seekTo(details.seekTime);
      }],
    ];
    for (const [action, handler] of handlers) {
      try {
        session.setActionHandler(action, handler);
      } catch {
        // Браузер не знает этого действия — остальные от этого не страдают.
      }
    }

    return () => {
      session.metadata = null;
      for (const [action] of handlers) {
        try {
          session.setActionHandler(action, null);
        } catch {
          // См. выше.
        }
      }
    };
  }, [playing, seekTo, stepSegment, elementRef]);

  // Состояние на экране блокировки: кнопка обязана показывать то, что есть.
  useEffect(() => {
    if (navigator.mediaSession === undefined) return;
    navigator.mediaSession.playbackState =
      status === "playing" ? "playing" : status === "paused" ? "paused" : "none";
  }, [status]);

  // Ползунок на экране блокировки. Без длительности система рисует его пустым.
  useEffect(() => {
    const media = elementRef.current;
    if (media === null || navigator.mediaSession?.setPositionState === undefined) return;
    if (!Number.isFinite(media.duration) || media.duration <= 0) return;
    try {
      navigator.mediaSession.setPositionState({
        duration: media.duration,
        playbackRate: media.playbackRate,
        position: Math.min(media.currentTime, media.duration),
      });
    } catch {
      // Значения разъехались между кадрами — следующий отчёт их поправит.
    }
  }, [status, rate, durationSeconds, elementRef]);
}
