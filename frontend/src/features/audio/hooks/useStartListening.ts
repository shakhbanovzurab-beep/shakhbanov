"use client";

import { useEffect, type Dispatch, type RefObject, type SetStateAction } from "react";

import { fetchCues, timeOfSegment, type Cues } from "../lib/cues";
import { storedRate, type PlayerStatus } from "../lib/player";
import { readPosition } from "../lib/position";
import {
  ARTICLE_SELECTOR,
  indexSegments,
  moveHighlight,
  segmentInView,
  type SegmentIndex,
} from "../lib/segments";

/** Класс на теле статьи, пока идёт прослушивание. */
const LISTENING_CLASS = "aud-live";

/** Ссылки и сеттеры движка, которые трогает первое включение. */
type Engine = {
  readonly elementRef: RefObject<HTMLAudioElement | null>;
  readonly cuesRef: RefObject<Cues | null>;
  readonly indexRef: RefObject<SegmentIndex>;
  readonly segmentRef: RefObject<number | null>;
  readonly pendingSeekRef: RefObject<number | null>;
  readonly setRateState: (rate: number) => void;
  readonly setStatus: Dispatch<SetStateAction<PlayerStatus>>;
};

/** Разметка, метки и первое включение — одним эффектом. */
export function useStartListening(postId: string, cuesUrl: string, engine: Engine) {
  const { elementRef, cuesRef, indexRef, segmentRef, pendingSeekRef, setRateState, setStatus } = engine;

  // --- Разметка, метки и первое включение ---
  //
  // Одним действием и в этом порядке. Откуда начинать, знают только метки:
  // читателю, прокрутившему статью, надо попасть в ту фразу, которую он
  // видит, а её время лежит в ленте. Пустить звук раньше и подвинуть его
  // потом — значит дать услышать чужой кусок и прыгнуть.
  useEffect(() => {
    const root = document.querySelector(ARTICLE_SELECTOR);
    const owned = indexSegments(root);
    indexRef.current = owned;
    root?.classList.add(LISTENING_CLASS);

    const abort = new AbortController();

    // Куда вставать, решается по разметке — без сети. Читатель, прокрутивший
    // статью, хочет слышать то, что видит; только что открывший её — продолжить
    // с прошлого раза. Различаются они ровно тем, ушёл ли текст из-под верхней
    // кромки экрана.
    const seen = segmentInView(owned);
    const saved = readPosition(postId);

    const media = elementRef.current;
    if (media !== null) {
      media.playbackRate = storedRate();
      setRateState(media.playbackRate);
      setStatus("loading");
      // Загрузка начинается сразу, не дожидаясь ленты меток. Ждать её перед
      // первым байтом значило добавлять к началу прослушивания целый обмен с
      // сервером — на мобильной сети это и есть та задержка, из-за которой
      // кнопка кажется неработающей.
      media.load();
      if (seen === 0) {
        // Читатель у начала статьи: место известно без меток, и звук идёт
        // немедленно.
        pendingSeekRef.current = (saved?.ms ?? 0) / 1000;
        void media.play().catch(() => setStatus("error"));
      }
    }

    void (async () => {
      const loaded = await fetchCues(cuesUrl, abort.signal);
      cuesRef.current = loaded;

      // Отдельного признака «эффект уже убрали» здесь нет и не нужно: React
      // обнуляет ссылку при размонтировании, а прерывание запроса берёт на
      // себя сигнал. Проверка элемента отвечает сразу на оба вопроса — есть
      // ли ещё кому играть.
      const late = elementRef.current;
      if (late === null || seen === 0) return;
      pendingSeekRef.current = loaded !== null ? timeOfSegment(loaded, seen) : (saved?.ms ?? 0) / 1000;
      if (late.readyState > 0 && pendingSeekRef.current !== null) {
        late.currentTime = pendingSeekRef.current;
        pendingSeekRef.current = null;
      }
      void late.play().catch(() => setStatus("error"));
    })();

    return () => {
      abort.abort();
      root?.classList.remove(LISTENING_CLASS);
      moveHighlight(owned, segmentRef.current, null);
      segmentRef.current = null;
    };
  }, [cuesUrl, postId, elementRef, cuesRef, indexRef, segmentRef, pendingSeekRef, setRateState, setStatus]);
}
