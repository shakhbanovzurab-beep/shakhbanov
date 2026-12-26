import { vi } from "vitest";

/**
 * Подменённая среда для характеризационного набора движка аудиоверсии.
 *
 * В jsdom у `<audio>` нет воспроизведения, у навигатора — `mediaSession` и
 * `sendBeacon`, у окна — `ResizeObserver` и прокрутки к элементу. Всё это
 * заменяется записывающими подделками: набор снимает не «что вызвал хук», а
 * что от этого стало видно на странице, в хранилище и на экране блокировки.
 */

type Media = HTMLMediaElement & { _paused?: boolean; _time?: number; _duration?: number; _ready?: number };

export type Stage = {
  beacons: { url: string; body: unknown }[];
  scrolled: string[];
  handlers: Map<string, ((details: { seekTime?: number }) => void) | null>;
  session: { metadata: unknown; playbackState: string; position: unknown };
  playFails: { value: boolean };
};

const ARTICLE =
  '<div class="art-body"><p><span data-s="0">Один.</span> <span data-s="1">Два.</span></p>' +
  '<p><span data-s="2">Три.</span></p></div>';

/** Ставит статью и все подделки; `scrolled` — читатель уже ушёл ниже начала. */
export function stage(scrolled: boolean): Stage {
  document.body.innerHTML = ARTICLE;
  const record: Stage = {
    beacons: [],
    scrolled: [],
    handlers: new Map(),
    session: { metadata: null, playbackState: "none", position: null },
    playFails: { value: false },
  };

  const proto = HTMLMediaElement.prototype as Media;
  vi.spyOn(proto, "load").mockImplementation(() => undefined);
  vi.spyOn(proto, "play").mockImplementation(function (this: Media) {
    if (record.playFails.value) return Promise.reject(new Error("отказ"));
    this._paused = false;
    return Promise.resolve();
  });
  vi.spyOn(proto, "pause").mockImplementation(function (this: Media) {
    this._paused = true;
    this.dispatchEvent(new Event("pause"));
  });
  for (const [name, field, fallback] of [
    ["paused", "_paused", true],
    ["currentTime", "_time", 0],
    ["duration", "_duration", Number.NaN],
    ["readyState", "_ready", 0],
  ] as const) {
    vi.spyOn(proto, name, "get").mockImplementation(function (this: Media) {
      return (this[field] as number | boolean | undefined) ?? fallback;
    });
  }
  vi.spyOn(proto, "currentTime", "set").mockImplementation(function (this: Media, value: number) {
    this._time = value;
  });

  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    const ordinal = Number((this as HTMLElement).dataset?.s ?? -1);
    const top = scrolled ? ordinal * 100 - 50 : 1000 + ordinal * 100;
    return { top, bottom: top + 20, left: 40, width: 640, right: 680, height: 20, x: 40, y: top, toJSON: () => ({}) };
  });
  Element.prototype.scrollIntoView = function (this: Element) {
    record.scrolled.push((this as HTMLElement).dataset.s ?? "?");
  };

  vi.stubGlobal("requestAnimationFrame", (tick: FrameRequestCallback) => setTimeout(() => tick(0), 16));
  vi.stubGlobal("cancelAnimationFrame", (id: number) => clearTimeout(id));
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  vi.stubGlobal("MediaMetadata", class { constructor(readonly init: unknown) {} });
  vi.stubGlobal("fetch", (url: string) =>
    Promise.resolve(
      url === "/audio/p-1.cues.json"
        ? Response.json({ version: 1, duration_ms: 4500, starts: [0, 1500, 3000] })
        : Response.json({}, { status: 404 }),
    ),
  );
  Object.defineProperty(navigator, "sendBeacon", {
    configurable: true,
    value: (url: string, blob: Blob) => {
      void blob.text().then((text) => record.beacons.push({ url, body: JSON.parse(text) }));
      return true;
    },
  });
  Object.defineProperty(navigator, "mediaSession", {
    configurable: true,
    value: {
      set metadata(value: unknown) {
        record.session.metadata = value;
      },
      get metadata() {
        return record.session.metadata;
      },
      set playbackState(value: string) {
        record.session.playbackState = value;
      },
      setActionHandler: (action: string, handler: ((details: { seekTime?: number }) => void) | null) =>
        record.handlers.set(action, handler),
      setPositionState: (position: unknown) => {
        record.session.position = position;
      },
    },
  });
  return record;
}

/** Снимает подделки и чистит хранилище — следующий тест начинает с нуля. */
export function unstage(): void {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "sendBeacon");
  Reflect.deleteProperty(navigator, "mediaSession");
  window.localStorage.clear();
  document.body.innerHTML = "";
  document.documentElement.removeAttribute("style");
}

/** Что видно снаружи: подсветка, классы, свойства корня и хранилище. */
export function surface(record: Stage) {
  const saved = window.localStorage.getItem("aud1:p-1");
  const position = saved === null ? null : (JSON.parse(saved) as { segment: number; ms: number });
  return {
    current: [...document.querySelectorAll(".aud-now")].map((node) => (node as HTMLElement).dataset.s),
    listening: document.querySelector(".art-body")?.classList.contains("aud-live") ?? false,
    column: document.documentElement.getAttribute("style"),
    position: position === null ? null : { segment: position.segment, ms: position.ms },
    rate: window.localStorage.getItem("aud1:rate"),
    scrolled: [...record.scrolled],
    session: {
      metadata: record.session.metadata,
      playbackState: record.session.playbackState,
      position: record.session.position,
      actions: [...record.handlers].filter(([, handler]) => handler !== null).map(([name]) => name),
    },
  };
}
