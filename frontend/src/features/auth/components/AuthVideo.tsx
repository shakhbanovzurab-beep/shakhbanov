"use client";

import { useSyncExternalStore } from "react";

/** Ширина, с которой окно входа делится пополам; та же стоит в разметке окна. */
const WIDE = "(min-width: 860px)";
const CALM = "(prefers-reduced-motion: reduce)";
const MEDIA = "/media/auth/mountain";

/** Подписка на медиазапрос: функция на запрос стабильна, иначе React переподписывался бы. */
function watch(query: string) {
  return (onChange: () => void) => {
    const list = window.matchMedia(query);
    list.addEventListener("change", onChange);
    return () => list.removeEventListener("change", onChange);
  };
}

const watchWide = watch(WIDE);
const watchCalm = watch(CALM);
const isWide = () => window.matchMedia(WIDE).matches;
const isCalm = () => window.matchMedia(CALM).matches;
const never = () => false;

/**
 * Видео в левой половине окна входа.
 *
 * Элемент `video` появляется только на широком экране и только после
 * проверки в браузере: скрыть его стилями мало — спрятанное видео браузер
 * всё равно скачивает, а телефону эти полмегабайта ни к чему. До проверки и
 * для тех, кто просил систему убрать движение, панель показывает кадр-постер
 * фоном — им же видео стартует, поэтому подмена не мигает.
 *
 * Видео декоративное и спрятано от чтения с экрана. Остановить его можно
 * системной настройкой «уменьшить движение»: тогда остаётся постер.
 */
export function AuthVideo() {
  const wide = useSyncExternalStore(watchWide, isWide, never);
  const calm = useSyncExternalStore(watchCalm, isCalm, never);

  if (!wide || calm) return null;

  return (
    <video
      aria-hidden="true"
      muted
      autoPlay
      loop
      playsInline
      preload="metadata"
      poster={`${MEDIA}-poster.webp`}
      // Элемент — ровно кадр 9:16, а не вся панель: так растушёвка ложится на
      // край картинки, а не на пустые поля вокруг неё. Края кадра уходят в
      // фон панели плавно — браузеры рисуют видео в своём цветовом профиле, и
      // жёсткий стык с фоном CSS на одних экранах незаметен, на других виден.
      className="absolute inset-y-0 left-1/2 aspect-[9/16] h-full -translate-x-1/2 object-cover [mask-image:linear-gradient(to_right,transparent,#000_7%,#000_93%,transparent)]"
    >
      <source src={`${MEDIA}.webm`} type="video/webm" />
      <source src={`${MEDIA}.mp4`} type="video/mp4" />
    </video>
  );
}
