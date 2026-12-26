"use client";

import { useEffect, useRef, useState } from "react";

import { useViewer } from "@/features/auth/hooks/useViewer";
import { trackEvents, trackPostView } from "@/features/analytics/lib/track";

/** Ниже этого порога отчёт не несёт информации и только шумит в статистике. */
const MIN_REPORTED_SECONDS = 1;
/** Доля прокрутки, с которой материал считается дочитанным. Совпадает с сервером. */
const COMPLETION_THRESHOLD = 0.9;
/** Заголовки разделов: только у них есть якоря, по которым читатель возвращается. */
const HEADING_SELECTOR = ".art-body h2[id], .art-body h3[id]";
/** Пометки предложений: по ним чтение переводится в место в озвучке. */
const SEGMENT_SELECTOR = ".art-body [data-s]";
/**
 * Граница, выше которой заголовок считается пройденным.
 *
 * Совпадает со `scroll-margin-top` заголовков в globals.css: возврат по якорю
 * ставит заголовок ровно на эту высоту, и раздел, записанный при уходе,
 * оказывается тем же, что читатель увидит при возвращении.
 */
const SECTION_TOP = 120;

type ReadingProgressProps = {
  postId: string;
};

/**
 * Полоса прогресса чтения, счётчик просмотров и замер продолжительности чтения.
 *
 * Прокрутка стреляет десятки раз в секунду, поэтому ширина полосы меняется
 * через ref напрямую в DOM: перерисовывать React-дерево на каждый кадр
 * значило бы ронять частоту кадров на длинных статьях.
 *
 * Время считается только пока вкладка на виду: статья, открытая в фоновой
 * вкладке на весь день, иначе испортила бы среднее по материалу.
 *
 * Вместе с глубиной уходит якорь последнего пройденного раздела: доля
 * прокрутки говорит, сколько осталось, но не говорит, куда вернуться, и блок
 * «Продолжить чтение» без неё открывал статью сверху.
 */
export function ReadingProgress({ postId }: ReadingProgressProps) {
  // Признак входа приходит из браузера: на сервере он делал маршрут
  // динамическим и снимал кэш со всей страницы статьи.
  const { user } = useViewer();
  const isAuthenticated = user !== null;
  const barRef = useRef<HTMLDivElement>(null);
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    trackPostView(postId);

    let frame = 0;
    let percent = 0;
    // Всё во внутреннем состоянии — миллисекунды видимого времени: отчёты
    // уходят дельтами, иначе каждый уход со страницы досчитывал бы заново
    // всё время с момента открытия.
    let visibleSince = document.visibilityState === "visible" ? Date.now() : 0;
    let visibleMs = 0;
    let reportedMs = 0;
    let reportedComplete = false;
    // Заголовки идут по документу сверху вниз, а глубина только растёт,
    // поэтому указатель двигается вперёд и никогда не пересматривает список
    // целиком: на длинном разборе это разница между парой сравнений за кадр
    // и обходом всех заголовков на каждый пиксель прокрутки.
    const headings = Array.from(document.querySelectorAll<HTMLElement>(HEADING_SELECTOR));
    let passed = -1;
    let anchor: string | null = null;

    // Предложения — вторая, более мелкая шкала того же пути по тексту. Якорь
    // говорит, в каком разделе читатель, а номер предложения переводится в
    // секунду озвучки: по нему «Слушать» начинает с того места, где человек
    // остановился читать, — в том числе на другом устройстве.
    //
    // Одна фраза бывает помечена несколькими элементами; берётся первый.
    const marks: HTMLElement[] = [];
    let seenOrdinal = -1;
    for (const element of document.querySelectorAll<HTMLElement>(SEGMENT_SELECTOR)) {
      const ordinal = Number(element.dataset.s);
      if (ordinal === seenOrdinal) continue;
      seenOrdinal = ordinal;
      marks.push(element);
    }
    let reached = -1;
    let segment: number | null = null;

    const pause = () => {
      if (visibleSince === 0) return;
      visibleMs += Date.now() - visibleSince;
      visibleSince = 0;
    };

    const resume = () => {
      if (visibleSince === 0) visibleSince = Date.now();
    };

    const update = () => {
      frame = 0;
      const root = document.documentElement;
      const max = root.scrollHeight - root.clientHeight;
      const ratio = max > 0 ? Math.min(1, root.scrollTop / max) : 0;
      if (barRef.current) barRef.current.style.transform = `scaleX(${ratio})`;
      setIsVisible(ratio > 0.01);
      if (ratio <= percent) return;
      percent = ratio;
      while (
        passed + 1 < headings.length &&
        headings[passed + 1].getBoundingClientRect().top <= SECTION_TOP
      ) {
        passed += 1;
      }
      if (passed >= 0) anchor = headings[passed].id;

      while (
        reached + 1 < marks.length &&
        marks[reached + 1].getBoundingClientRect().top <= SECTION_TOP
      ) {
        reached += 1;
      }
      if (reached >= 0) segment = Number(marks[reached].dataset.s);
    };

    const onScroll = () => {
      if (frame === 0) frame = requestAnimationFrame(update);
    };

    /** Отдаёт серверу время и глубину, накопленные с прошлого отчёта. */
    const flush = () => {
      pause();
      const seconds = Math.floor((visibleMs - reportedMs) / 1000);
      const completed = percent >= COMPLETION_THRESHOLD && !reportedComplete;
      if (seconds < MIN_REPORTED_SECONDS && !completed) return;

      reportedMs += seconds * 1000;
      const events: Parameters<typeof trackEvents>[0] = [
        {
          event_type: "post_scroll",
          post_id: postId,
          scroll_depth: Number(percent.toFixed(3)),
          dwell_seconds: Math.min(seconds, 86_400),
        },
      ];
      if (completed) {
        reportedComplete = true;
        events.push({ event_type: "post_read_complete", post_id: postId });
      }
      void trackEvents(events, { beacon: true });

      // Личный прогресс нужен только вошедшему: гостю сервер ответит 401,
      // и запрос был бы потрачен впустую.
      if (isAuthenticated && seconds >= MIN_REPORTED_SECONDS) {
        navigator.sendBeacon?.(
          `/api/v1/posts/${postId}/progress`,
          new Blob(
            [
              JSON.stringify({
                percent,
                scroll_depth: percent,
                seconds_spent: Math.min(seconds, 86_400),
                anchor,
                segment,
              }),
            ],
            { type: "application/json" },
          ),
        );
      }
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === "hidden") flush();
      else resume();
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("pagehide", flush);
    update();

    return () => {
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.removeEventListener("pagehide", flush);
      if (frame) cancelAnimationFrame(frame);
      flush();
    };
  }, [postId, isAuthenticated]);

  return (
    <div
      className="fixed inset-x-0 top-0 z-50 h-0.5 bg-transparent"
      aria-hidden
      data-visible={isVisible ? "" : undefined}
    >
      <div ref={barRef} className="h-full origin-left scale-x-0 bg-[var(--color-accent)] transition-none" />
    </div>
  );
}
