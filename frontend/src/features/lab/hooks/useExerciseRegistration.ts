"use client";

import { useEffect, useRef, type RefObject } from "react";

import type { LabApi } from "../api/contract";
import type { ExerciseState } from "../lib/exercise-machine";
import { inspectBlock } from "../lib/inspect";
import { registerLabBlock, type LabCommandOutcome } from "../lib/registry";
import type { CheckVerdict, ExecutionResult, ExerciseDefinition } from "../types";

/** Свежее состояние и действия задания — то, чем реестр отвечает Leo. */
type LiveExercise = {
  readonly state: ExerciseState;
  readonly runAsync: () => Promise<ExecutionResult>;
  readonly checkAsync: () => Promise<CheckVerdict>;
  readonly setCode: (code: string) => void;
  readonly reset: () => void;
  readonly stop: () => void;
  readonly exercise: ExerciseDefinition;
};

/** Ставит задание на учёт в реестре блоков: снимок для Leo и исполнение его команд. */
export function useExerciseRegistration(
  api: LabApi,
  blockId: string,
  codeRef: RefObject<string>,
  live: LiveExercise,
) {
  /**
   * Учёт в реестре блоков.
   *
   * Свежие действия и состояние держатся в ссылке: перерегистрировать блок на
   * каждое нажатие клавиши нельзя — подписчики реестра перерисовывались бы
   * вместе с редактором.
   */
  const { state, runAsync, checkAsync, setCode, reset, stop, exercise } = live;
  const latest = useRef({ state, runAsync, checkAsync, setCode, reset, stop, exercise });
  useEffect(() => {
    latest.current = { state, runAsync, checkAsync, setCode, reset, stop, exercise };
  }, [state, runAsync, checkAsync, setCode, reset, stop, exercise]);

  useEffect(
    () =>
      registerLabBlock(blockId, {
        snapshot: () => {
          const current = latest.current;
          return {
            id: blockId,
            kind: "exercise",
            title: current.exercise.title,
            language: current.exercise.language,
            datasetId: current.exercise.dataset_id,
            exercise: {
              id: current.exercise.id,
              title: current.exercise.title,
              statement: current.exercise.statement,
              requirements: current.exercise.requirements,
            },
            // Код берётся из ссылки, а не из состояния: снимок могут
            // попросить сразу после правки, до следующей отрисовки.
            code: codeRef.current,
            phase: current.state.phase,
            lastResult: current.state.result ?? undefined,
          };
        },
        execute: async (command): Promise<LabCommandOutcome> => {
          const current = latest.current;
          switch (command.type) {
            case "write":
              current.setCode(command.code);
              return { ok: true, note: `Код записан в «${current.exercise.title}».` };

            case "run": {
              // Код берётся из состояния на момент запуска: команда «впиши и
              // запусти» приходит двумя вызовами, и второй должен увидеть
              // результат первого, а не значение времён регистрации.
              const result = await current.runAsync();
              return {
                ok: result.status === "success",
                note:
                  result.status === "success"
                    ? `Запустил «${current.exercise.title}».`
                    : `Запуск «${current.exercise.title}» закончился ошибкой.`,
                result,
              };
            }

            case "check": {
              const verdict = await current.checkAsync();
              return { ok: verdict.verdict === "correct", note: "Проверил решение.", verdict };
            }

            case "stop":
              current.stop();
              return { ok: true, note: "Остановил счёт." };

            case "outputs":
            case "probe":
              // Осмотр ничего не меняет и подтверждения не требует. Запуск —
              // если он вообще нужен — идёт в ту же сессию, что и решение:
              // отдельного пути исполнения для агента нет.
              return (
                (await inspectBlock(
                  api,
                  {
                    language: current.exercise.language,
                    datasetId: current.exercise.dataset_id,
                    sessionId: `exercise-${current.exercise.id}`,
                    query: codeRef.current,
                  },
                  current.state.result,
                  command,
                )) ?? { ok: false, note: "Такой осмотр заданию не подходит." }
              );

            case "reset":
              current.reset();
              return { ok: true, note: `Вернул «${current.exercise.title}» к исходному коду.` };

            default:
              return { ok: false, note: "У задания нет ячеек — этой командой им не управлять." };
          }
        },
      }),
    [api, blockId, codeRef],
  );
}
