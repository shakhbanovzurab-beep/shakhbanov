"use client";

import { useCallback, useRef, useState } from "react";

import { useLabApi } from "../api/LabApiProvider";
import type { CommOutput, LabLanguage, LabOutput } from "../types";

/**
 * Канал виджетов одной ячейки.
 *
 * Сообщения из ядра приезжают вместе с выводом — в нём же и лежат. Обратная
 * половина канала живёт здесь: когда читатель двигает ползунок, сообщение
 * уходит в ядро отдельным запросом, а всё, что ответил обработчик, дописывается
 * к списку — и доезжает до виджета тем же путём, что и первое состояние.
 *
 * Поэтому список сообщений — состояние, а не производная от вывода: половина
 * его приходит уже после того, как ячейка досчиталась.
 *
 * Сообщения одной модели идут по очереди, а не веером. Ползунок за одно
 * движение выдаёт их десятками, и каждое было отдельным запросом: читатель
 * успевал исчерпать минутный предел обращений — и следующая ячейка получала
 * отказ из-за подвигавшегося ползунка. Пока запрос в пути, копится только
 * последнее значение: промежуточные положения ползунка ядру не нужны, а
 * ответы, разъехавшиеся по времени, ещё и возвращали виджет назад.
 */

/** Сообщения канала из готового вывода: остальное к виджетам не относится. */
function commsOf(outputs: readonly LabOutput[]): CommOutput[] {
  const found: CommOutput[] = [];
  for (const output of outputs) {
    if (output.type === "comm") found.push(output);
  }
  return found;
}

/** Одно сообщение виджета, ждущее своей очереди. */
type Message = { data: Record<string, unknown>; buffers: string[] };

/** Очередь одной модели: занят ли канал и какое значение ждёт отправки. */
type Queue = { busy: boolean; waiting: Message | null };

export type WidgetChannel = {
  messages: readonly CommOutput[];
  send?: (comm_id: string, data: Record<string, unknown>, buffers: string[]) => void;
};

export function useWidgetChannel(
  outputs: readonly LabOutput[],
  session?: { id: string; language: LabLanguage },
): WidgetChannel {
  const api = useLabApi();
  // Ответы ядра хранятся вместе с выводом, к которому относятся. Новый
  // запуск — новая жизнь моделей: сообщения прошлой ячейки к ним не
  // относятся, и применять их значило бы править то, чего уже нет. Сравнение
  // по ссылке на вывод и есть эта граница — без эффекта, который сбрасывал бы
  // состояние лишней перерисовкой.
  const [answers, setAnswers] = useState<{
    source: readonly LabOutput[];
    messages: readonly CommOutput[];
  }>(() => ({ source: outputs, messages: [] }));
  const initial = commsOf(outputs);
  const extra = answers.source === outputs ? answers.messages : [];

  /**
   * Очередь на модель: занят ли канал и что ждёт отправки.
   *
   * Ссылка, а не состояние: очередь меняется на каждое движение ползунка, и
   * перерисовывать от неё виджет нечего — снаружи видно только ответ ядра.
   */
  const queues = useRef(new Map<string, Queue>());

  const apply = useCallback(
    (answer: readonly CommOutput[]) => {
      if (answer.length === 0) return;
      setAnswers((current) =>
        current.source === outputs
          ? { source: outputs, messages: [...current.messages, ...answer] }
          : { source: outputs, messages: [...answer] },
      );
    },
    [outputs],
  );

  const send = useCallback(
    (comm_id: string, data: Record<string, unknown>, buffers: string[]) => {
      const sendComm = api.sendComm;
      if (sendComm === undefined || session === undefined) return;

      const queue = queues.current.get(comm_id) ?? { busy: false, waiting: null };
      queues.current.set(comm_id, queue);
      queue.waiting = { data, buffers };
      if (queue.busy) return;

      const drain = async () => {
        queue.busy = true;
        try {
          while (queue.waiting !== null) {
            const message = queue.waiting;
            queue.waiting = null;
            const result = await sendComm({
              language: session.language,
              session_id: session.id,
              comm_id,
              msg_type: "comm_msg",
              data: message.data,
              buffers: message.buffers,
            });
            apply(commsOf(result.outputs));
          }
        } catch {
          // Сессия могла остыть. Виджет остаётся на экране в том виде, в
          // каком был: сообщать читателю о неудавшемся движении ползунка
          // строкой в выводе было бы хуже, чем не сообщать.
        } finally {
          queue.busy = false;
        }
      };
      void drain();
    },
    [api, apply, session],
  );

  const usable = api.sendComm !== undefined && session !== undefined;
  return {
    messages: extra.length === 0 ? initial : [...initial, ...extra],
    send: usable ? send : undefined,
  };
}
