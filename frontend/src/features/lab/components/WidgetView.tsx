"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { chromeText } from "../lib/chrome-text";
import { FRAME_PATH } from "../lib/frame";
import type { CommOutput, WidgetOutput } from "../types";

/**
 * Виджет ipywidgets в выводе ячейки.
 *
 * Компонент сам ничего не рисует: разметку виджета делает настоящий менеджер
 * ipywidgets внутри изолированного фрейма. Здесь — только мост: сообщения
 * канала уходят внутрь, ответы читателя выходят наружу и едут в ядро.
 *
 * Фрейм без `allow-same-origin` намеренно: состояние моделей пишет код
 * читателя, и виджет `HTML` — это его разметка. На странице сайта она
 * означала бы доступ к cookie; во фрейме с непрозрачным происхождением
 * достать оттуда нечего.
 */

/** Высота, пока фрейм не сообщил свою: примерно один ползунок с подписью. */
const FALLBACK_HEIGHT = 60;

/** Потолок: дальше виджет прокручивается внутри фрейма. */
const MAX_HEIGHT = 900;

export type WidgetViewProps = {
  output: WidgetOutput;
  /** Сообщения канала, пришедшие из ядра, — в том порядке, в каком пришли. */
  messages: readonly CommOutput[];
  /** Отправляет сообщение обратно в ядро. Без него виджет неподвижен. */
  onSend?: (comm_id: string, data: Record<string, unknown>, buffers: string[]) => void;
};

export function WidgetView({ output, messages, onSend }: WidgetViewProps) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(FALLBACK_HEIGHT);
  // Сколько сообщений уже отдано фрейму: канал дописывается по мере ответов
  // ядра, и посылать одно и то же дважды нельзя — модель применит правку
  // повторно.
  const delivered = useRef(0);
  const ready = useRef(false);

  const feed = useCallback((from: number) => {
    const window_ = frame.current?.contentWindow;
    if (window_ === null || window_ === undefined) return;
    window_.postMessage(
      {
        kind: "lab-widget-feed",
        messages: messages.slice(from),
        model_id: output.model_id,
      },
      "*",
    );
    delivered.current = messages.length;
  }, [messages, output.model_id]);

  const listen = useCallback(
    (event: MessageEvent) => {
      // Принимается только своё: происхождение у фрейма непрозрачное, и
      // сверять его нечем — сверяется источник.
      if (event.source !== frame.current?.contentWindow) return;
      const data: unknown = event.data;
      if (typeof data !== "object" || data === null) return;
      const message = data as {
        kind?: unknown;
        height?: unknown;
        comm_id?: unknown;
        data?: unknown;
        buffers?: unknown;
      };

      if (message.kind === "lab-frame-ready") {
        ready.current = true;
        feed(0);
        return;
      }
      if (message.kind === "lab-frame-height" && typeof message.height === "number") {
        setHeight(Math.min(Math.max(message.height, 24), MAX_HEIGHT));
        return;
      }
      if (message.kind === "lab-widget-send" && typeof message.comm_id === "string") {
        const buffers = Array.isArray(message.buffers) ? (message.buffers as string[]) : [];
        onSend?.(message.comm_id, (message.data ?? {}) as Record<string, unknown>, buffers);
      }
    },
    [feed, onSend],
  );

  useEffect(() => {
    window.addEventListener("message", listen);
    return () => window.removeEventListener("message", listen);
  }, [listen]);

  // Новые сообщения ядра доезжают до фрейма, как только появляются: так
  // обработчик в Python двигает ползунок, а не только читатель.
  useEffect(() => {
    if (ready.current && messages.length > delivered.current) feed(delivered.current);
  }, [feed, messages]);

  return (
    <div className="lab-out px-4 py-2">
      <iframe
        ref={frame}
        // Скрипты работают, до страницы не достают: этим чужая разметка и
        // становится безопасной.
        sandbox="allow-scripts allow-popups allow-downloads"
        src={FRAME_PATH}
        title={chromeText().widget}
        className="block w-full border-0"
        style={{ height }}
      />
    </div>
  );
}
