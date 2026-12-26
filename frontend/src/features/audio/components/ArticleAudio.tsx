"use client";

import dynamic from "next/dynamic";
import { useCallback, useState } from "react";
import { preconnect } from "react-dom";

import type { Locale, PostAudio } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { HeadphonesIcon } from "./icons";
import type { PlayerLabels } from "./PlayerBar";

/**
 * Сеанс прослушивания приезжает отдельным куском.
 *
 * Он тянет за собой движок синхронизации, панель и работу с разметкой —
 * всё, что нужно слушателю и не нужно читателю. Страница статьи получает
 * только кнопку; остальное догружается по нажатию, то есть не участвует ни в
 * первой отрисовке, ни в бюджете маршрута.
 *
 * `ssr: false` здесь не оптимизация, а требование: сеанс с первой строки
 * работает с `window`, `localStorage` и элементом `audio`.
 */
const AudioSession = dynamic(
  () => import("./AudioSession").then((module) => module.AudioSession),
  { ssr: false },
);

type ArticleAudioProps = {
  readonly postId: string;
  readonly audio: PostAudio;
  readonly locale: Locale;
  /** Подпись материала на экране блокировки телефона. */
  readonly title: string;
  readonly author: string;
};

/**
 * Обложка для экрана блокировки.
 *
 * Растровая и квадратная: вектор экран блокировки не берёт, а неквадратную
 * картинку обрезает по своему усмотрению. Путь относительный — в
 * абсолютный он превращается уже в браузере: iOS относительный адрес в
 * метаданных не разрешает и показывает вместо обложки серый прямоугольник.
 */
const COVER_PATH = "/audio-cover.png";
const SITE_NAME = "shakhbanov.org";

/** Длительность в виде «18 мин» — рядом с оценкой времени чтения. */
function minutesOf(seconds: number): number {
  return Math.max(1, Math.round(seconds / 60));
}

/**
 * Кнопка «Слушать» под заголовком статьи и сеанс, который она открывает.
 *
 * Кнопка стоит рядом с «сохранить» и «поделиться» — там, где читатель уже
 * ищет действия над материалом, — и показывает длительность: решение слушать
 * зависит от того, восемнадцать это минут или час.
 */
export function ArticleAudio({
  postId,
  audio,
  locale,
  title,
  author,
}: ArticleAudioProps) {
  // Два состояния, а не одно. `started` — сеанс заведён и звук существует;
  // `shown` — панель на экране. Разводятся они затем, что спрятать панель и
  // перестать слушать — разные желания: читатель убирает управление, чтобы
  // оно не закрывало текст, и продолжает слушать.
  // Рукопожатие с хранилищем делается заранее, ещё до нажатия: разрешение
  // имени, TCP и TLS на мобильной сети занимают те самые полсекунды, которые
  // читатель считает задержкой самой кнопки. Данных это не грузит.
  preconnect(new URL(audio.url).origin);

  const [started, setStarted] = useState(false);
  const [shown, setShown] = useState(false);
  const t = getDictionary(locale);
  const hide = useCallback(() => setShown(false), []);
  const toggle = useCallback(() => {
    setStarted(true);
    setShown((was) => !was);
  }, []);

  const labels: PlayerLabels = {
    player: t.audioPlayer,
    play: t.audioPlay,
    pause: t.audioPause,
    rewind: t.audioRewind,
    forward: t.audioForward,
    position: t.audioPosition,
    speed: t.audioSpeed,
    volume: t.audioVolume,
    mute: t.audioMute,
    unmute: t.audioUnmute,
    follow: t.audioFollow,
    unfollow: t.audioUnfollow,
    close: t.audioClose,
    hide: t.audioHide,
    loading: t.audioLoading,
    failed: t.audioFailed,
    retry: t.audioRetry,
  };

  return (
    <>
      <button
        type="button"
        onClick={toggle}
        aria-pressed={shown}
        title={t.audioHint}
        className="lift flex h-10 items-center gap-2 rounded-full border border-[var(--color-divider)] px-3.5 text-[14px] font-semibold hover:bg-[var(--color-surface)] aria-pressed:border-[var(--color-accent)] aria-pressed:text-[var(--color-accent)]"
      >
        <HeadphonesIcon className="size-[18px]" />
        {t.audioListen}
        <span className="text-[12px] font-normal tabular-nums opacity-55">
          {minutesOf(audio.duration_seconds)}&nbsp;{t.min}
        </span>
      </button>
      {started ? (
        <AudioSession
          postId={postId}
          audio={audio}
          playing={{ title, author, site: SITE_NAME, cover: COVER_PATH }}
          labels={labels}
          hidden={!shown}
          onHide={hide}
        />
      ) : null}
    </>
  );
}
