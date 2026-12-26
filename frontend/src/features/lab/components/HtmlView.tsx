"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { chromeText } from "../lib/chrome-text";
import { FRAME_PATH } from "../lib/frame";
import type { HtmlOutput } from "../types";

/**
 * Интерактивная визуализация: plotly, bokeh, размеченная таблица pandas.
 *
 * Разметку писал код читателя, поэтому она открывается во фрейме-песочнице
 * без `allow-same-origin`. Браузер даёт такому фрейму уникальное непрозрачное
 * происхождение: его скрипты не видят ни страницу, ни cookie, ни хранилище
 * сайта — даже адрес не совпадает. Дать `allow-same-origin` вместе с
 * `allow-scripts` значило бы отменить песочницу целиком: фрейм смог бы снять
 * её с себя сам.
 *
 * Фрейм открывается по адресу, а не через `srcdoc`, и это не мелочь.
 * Политика содержимого действует на документ: у `srcdoc` она наследуется от
 * страницы, которая запрещает сторонние скрипты, — и plotly, грузящий свою
 * библиотеку с CDN, не рисовался вовсе, молча. У документа по адресу
 * политика своя, разрешающая ровно те три источника, с которых эти
 * библиотеки и грузятся.
 *
 * Высоту фрейм сообщает о себе сам: снаружи её не измерить, а гадать нельзя —
 * график на четыреста пикселей и таблица на две тысячи требуют разного. В
 * ответ на молчание остаётся запасная высота: библиотека могла и не
 * загрузиться.
 */

/** Высота, пока фрейм не сообщил свою. Примерно график среднего размера. */
const FALLBACK_HEIGHT = 420;

/** Потолок: за ним содержимое прокручивается внутри фрейма. */
const MAX_HEIGHT = 900;

export function HtmlView({ output }: { output: HtmlOutput }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(output.height ?? FALLBACK_HEIGHT);

  const listen = useCallback(
    (event: MessageEvent) => {
      // Сообщение принимается только от своего фрейма: происхождение у него
      // непрозрачное, и сверять его нечем — сверяется источник.
      if (event.source !== frame.current?.contentWindow) return;
      const data: unknown = event.data;
      if (typeof data !== "object" || data === null) return;
      const message = data as { kind?: unknown; height?: unknown };

      // Фрейм готов принимать: разметка едет сообщением, а не адресом —
      // график на сотню килобайт в адрес не поместится.
      if (message.kind === "lab-frame-ready") {
        frame.current?.contentWindow?.postMessage(
          { kind: "lab-frame-html", html: output.html },
          "*",
        );
        return;
      }
      if (message.kind === "lab-frame-height" && typeof message.height === "number") {
        setHeight(Math.min(Math.max(message.height, 80), MAX_HEIGHT));
      }
    },
    [output.html],
  );

  useEffect(() => {
    window.addEventListener("message", listen);
    return () => window.removeEventListener("message", listen);
  }, [listen]);

  return (
    <div className="lab-out px-4 py-3">
      <iframe
        ref={frame}
        // Без `allow-same-origin`: скрипты внутри работают, до страницы не
        // достают. Это и делает чужую разметку безопасной.
        sandbox="allow-scripts allow-popups allow-downloads"
        src={FRAME_PATH}
        title={chromeText().html}
        loading="lazy"
        className="block w-full rounded-md border border-[var(--color-divider)] bg-white"
        style={{ height }}
      />
    </div>
  );
}
