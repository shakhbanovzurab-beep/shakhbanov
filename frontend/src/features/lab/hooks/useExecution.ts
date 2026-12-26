"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { LabApi } from "../api/contract";
import { execute, resultOf } from "../lib/execute";
import type { ExecuteRequest, ExecutionResult, LabOutput } from "../types";

/**
 * Запуск кода: один и тот же для задания, ноутбука и свободной консоли.
 *
 * Здесь живут три вещи, которые иначе расползлись бы по компонентам: отмена
 * через `AbortController`, поток вывода до конца работы и обрыв запроса при
 * уходе со страницы. Компоненту остаётся показать `outputs` и нажать `run`.
 */

export type ExecutionState = {
  isRunning: boolean;
  result: ExecutionResult | null;
  /** Вывод, накопленный потоком: показывается, пока запуск не кончился. */
  live: LabOutput[];
};

const IDLE: ExecutionState = { isRunning: false, result: null, live: [] };

export function useExecution(api: LabApi) {
  const [state, setState] = useState<ExecutionState>(IDLE);
  // Контроллер нужен обработчику «Остановить», но перерисовки от него не
  // зависят — поэтому ref, а не состояние.
  const running = useRef<AbortController | null>(null);

  useEffect(() => () => running.current?.abort(), []);

  const stop = useCallback(() => running.current?.abort(), []);

  const run = useCallback(
    async (request: ExecuteRequest): Promise<ExecutionResult> => {
      // Второй запуск поверх первого отменяет его: два потока вывода в одну
      // панель писать нельзя.
      running.current?.abort();
      const controller = new AbortController();
      running.current = controller;
      setState({ isRunning: true, result: null, live: [] });

      try {
        const result = await execute(api, request, controller.signal, (output) => {
          setState((current) => ({ ...current, live: [...current.live, output] }));
        });
        setState({ isRunning: false, result, live: [] });
        return result;
      } catch (error) {
        // Отмена тоже показывается результатом: читатель нажал «Остановить» и
        // должен увидеть «Остановлено», а не молчаливый возврат в исходное.
        const result = resultOf(error);
        setState({ isRunning: false, result, live: [] });
        return result;
      } finally {
        if (running.current === controller) running.current = null;
      }
    },
    [api],
  );

  const clear = useCallback(() => setState(IDLE), []);

  return { ...state, run, stop, clear };
}
