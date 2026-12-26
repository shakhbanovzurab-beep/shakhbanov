/**
 * Загрузка скриптов сторонних сервисов. Счётчики грузятся только после
 * согласия читателя на категорию — проверку делает `TrackerScripts`, а не
 * этот файл, поэтому сам по себе он ничего не грузит. Рекламную сеть грузит
 * рекламный блок, когда он виден (`AdSlot`).
 */

import { loadGtm } from "./gtm";
import { injectScript } from "./inject-script";
import type { TrackerId } from "./trackers";

type YandexMetrika = ((...args: unknown[]) => void) & {
  a?: unknown[][];
  l?: number;
};

type YandexAdvManager = {
  render: (params: { blockId: string; renderTo: string }) => void;
};

declare global {
  interface Window {
    ym?: YandexMetrika;
    yaContextCb?: (() => void)[];
    Ya?: { Context?: { AdvManager?: YandexAdvManager } };
  }
}

/**
 * Метрика по требованию Y-02: просмотры, внешние ссылки, точный отказ;
 * вебвизор выключен. Просмотры при переходах внутри сайта отправляются
 * вручную (`trackPageView`), поэтому `defer: true` — иначе первая страница
 * считалась бы дважды.
 */
function loadMetrika(counter: string): void {
  if (!window.ym) {
    const queue: YandexMetrika = (...args: unknown[]) => {
      (queue.a ??= []).push(args);
    };
    queue.l = Date.now();
    window.ym = queue;
  }
  injectScript("https://mc.yandex.ru/metrika/tag.js");
  window.ym(Number(counter), "init", {
    defer: true,
    clickmap: false,
    trackLinks: true,
    accurateTrackBounce: true,
    webvisor: false,
  });
}

/** Счётчики, которые грузятся по согласию; РСЯ сюда не входит. */
export type ConsentedTrackerId = Exclude<TrackerId, "rsya">;

export function loadTracker(id: ConsentedTrackerId, key: string): void {
  if (id === "metrika") loadMetrika(key);
  else loadGtm(key);
}

/**
 * Показ блока РСЯ в контейнере `renderTo` — так же, как это делает код из
 * кабинета сети, только загрузчик сети вставляется один раз на визит.
 * Повторный показ того же блока при переходе к другой статье — тот же
 * `blockId` в новом контейнере со своим `id` (справка РСЯ, «Возможности
 * кода рекламного блока», ленты с бесконечной прокруткой).
 */
export function renderRsya(blockId: string, renderTo: string): void {
  window.yaContextCb ??= [];
  window.yaContextCb.push(() => window.Ya?.Context?.AdvManager?.render({ blockId, renderTo }));
  injectScript("https://yandex.ru/ads/system/context.js");
}

/** Просмотр страницы для счётчиков, загруженных в этом визите. */
export function trackPageView(counter: string, url: string, referer: string): void {
  window.ym?.(Number(counter), "hit", url, { referer });
}
