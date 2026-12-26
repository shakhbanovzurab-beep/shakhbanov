"use client";

import { useEffect, useEffectEvent } from "react";

import type { PostAudio } from "@/shared/api/types";

import { useArticleAudio } from "../hooks/useArticleAudio";
import { FORWARD_SECONDS, REWIND_SECONDS, type NowPlaying } from "../lib/player";
import { PlayerBar, type PlayerLabels } from "./PlayerBar";

type AudioSessionProps = {
  readonly postId: string;
  readonly audio: PostAudio;
  readonly playing: NowPlaying;
  readonly labels: PlayerLabels;
  /** Панель скрыта, но звук идёт: сеанс живёт, пока читатель слушает. */
  readonly hidden: boolean;
  readonly onHide: () => void;
};

/** Поля и редакторы забирают клавиши себе: читатель печатает, а не слушает. */
function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/**
 * Сеанс прослушивания: элемент `audio`, панель и клавиатура.
 *
 * Появляется только после нажатия «Слушать» и грузится отдельным куском —
 * вместе со всем движком синхронизации. Читатель, который слушать не
 * собирается, не получает ни его кода, ни звука, ни ленты меток: на странице
 * статьи до нажатия нет ничего, кроме самой кнопки.
 */
export function AudioSession({
  postId,
  audio,
  playing,
  labels,
  hidden,
  onHide,
}: AudioSessionProps) {
  const { state, actions, elementRef, clockRef, scrubberRef } = useArticleAudio(
    postId,
    audio,
    playing,
  );

  // Закрытие вызывается из обработчика, но подпиской не управляет: обёрнутое
  // так, оно всегда видит свежий проп и при этом не входит в зависимости.
  // Иначе перерисовка родителя снимала бы и ставила слушателя клавиатуры
  // заново — на каждое движение ползунка громкости.
  const close = useEffectEvent(() => onHide());

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || isTyping(event.target)) return;
      // Буквы названы в обеих раскладках: сайт русскоязычный, и требовать
      // переключения раскладки ради паузы — это не сокращение, а препятствие.
      switch (event.key) {
        case " ":
        case "k":
        case "л":
          event.preventDefault();
          actions.toggle();
          break;
        case "ArrowLeft":
          event.preventDefault();
          if (event.shiftKey) actions.stepSegment(-1);
          else actions.nudge(-REWIND_SECONDS);
          break;
        case "ArrowRight":
          event.preventDefault();
          if (event.shiftKey) actions.stepSegment(1);
          else actions.nudge(FORWARD_SECONDS);
          break;
        case "Escape":
          close();
          break;
        default:
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [actions]);

  return (
    <>
      {/*
        `preload="none"` обязателен: без него браузер тянет дорожку сразу при
        появлении элемента, а это мегабайты на странице, которую могли открыть
        ради текста. Загрузка начинается с первым `play()`.
      */}
      <audio ref={elementRef} src={audio.url} preload="none" />
      {/* Панель прячется, а сеанс остаётся: звук идёт дальше, подсветка ведёт
          текст, место запоминается. Снять её и оставить слушать — разные
          действия, и кнопка в панели делает именно второе. */}
      {hidden ? null : (
        <PlayerBar
          state={state}
          actions={actions}
          clockRef={clockRef}
          scrubberRef={scrubberRef}
          labels={labels}
          onClose={onHide}
        />
      )}
    </>
  );
}
