"use client";

import {
  createContext,
  use,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useReducer,
  useRef,
  type ReactNode,
} from "react";

import type { Locale } from "@/shared/api/types";

import { useLabApi } from "../api/LabApiProvider";
import { useExecution } from "../hooks/useExecution";
import { useExerciseRegistration } from "../hooks/useExerciseRegistration";
import { clearDraft, readDraft, writeDraft } from "../lib/draft-storage";
import { canCheck, initialState, reduce, type ExerciseState } from "../lib/exercise-machine";
import { getLabLabels, type LabLabels } from "../lib/labels";
import { touchLabBlock } from "../lib/registry";
import type { CheckVerdict, ExecutionResult, ExerciseDefinition, LabOutput } from "../types";

/**
 * Состояние одного задания и всё, что с ним делают.
 *
 * Провайдер — единственное место, которое знает, как это состояние устроено:
 * редьюсер, черновик в браузере, вызовы API и отмена запуска спрятаны здесь.
 * Части задания — условие, редактор, панель запуска, вердикт — читают готовый
 * интерфейс и остаются переставляемыми: их порядок и состав задаёт страница,
 * а не компонент задания.
 *
 * Он же ставит задание на учёт в реестре блоков: тем же набором действий
 * пользуется чат Leo, когда читатель просит запустить или решить задачу.
 */

type ExerciseContextValue = {
  state: ExerciseState & { live: LabOutput[]; canCheck: boolean };
  actions: {
    setCode: (code: string) => void;
    run: () => void;
    stop: () => void;
    check: () => void;
    reset: () => void;
    revealHint: () => void;
    complete: () => void;
  };
  meta: {
    exercise: ExerciseDefinition;
    labels: LabLabels;
    locale: Locale;
    /** Имя блока в реестре: по нему Leo находит задание и показывает его. */
    blockId: string;
  };
};

const ExerciseContext = createContext<ExerciseContextValue | null>(null);

export function useExercise(): ExerciseContextValue {
  const value = use(ExerciseContext);
  if (!value) throw new Error("useExercise вызван вне ExerciseProvider");
  return value;
}

export function ExerciseProvider({
  exercise,
  locale,
  children,
}: {
  exercise: ExerciseDefinition;
  locale: Locale;
  children: ReactNode;
}) {
  const api = useLabApi();
  const [state, dispatch] = useReducer(reduce, exercise.starter_code, initialState);
  const execution = useExecution(api);
  const labels = getLabLabels(locale);
  // Идентификатор блока уникален в пределах страницы: одно и то же задание
  // может стоять в материале дважды, и адресовать их надо по отдельности.
  const blockId = useId();

  // Проверка идёт отдельным запросом и своей отменой: остановка запуска не
  // должна отменять проверку и наоборот.
  const checking = useRef<AbortController | null>(null);
  useEffect(() => () => checking.current?.abort(), []);

  /**
   * Черновик поднимается после гидратации, а не в начальном состоянии:
   * localStorage на сервере нет, и его значение разошлось бы с разметкой,
   * пришедшей со страницей.
   */
  useEffect(() => {
    const draft = readDraft(exercise.id);
    if (draft !== null && draft !== exercise.starter_code) {
      dispatch({ type: "edited", code: draft });
    }
  }, [exercise.id, exercise.starter_code]);

  /**
   * Текущий код — синхронно.
   *
   * Состояние обновится только к следующей отрисовке, а чат Leo присылает
   * «впиши» и «запусти» подряд: между ними React перерисоваться не успевает, и
   * запуск брал прежний код — решение уезжало в редактор, а выполнялась
   * заготовка. Ссылка обновляется в самом обработчике правки, поэтому запуск
   * всегда видит то, что в редакторе сейчас.
   */
  const codeRef = useRef(state.code);

  const setCode = useCallback(
    (code: string) => {
      codeRef.current = code;
      dispatch({ type: "edited", code });
      writeDraft(exercise.id, code);
      touchLabBlock(blockId);
    },
    [blockId, exercise.id],
  );

  // Код меняется и мимо `setCode` — черновиком при загрузке и сбросом.
  useEffect(() => {
    codeRef.current = state.code;
  }, [state.code]);

  /**
   * Запуск и проверка возвращают результат.
   *
   * Кнопкам он не нужен — они читают состояние, — но чат Leo запускает код и
   * тут же рассказывает, что вышло, и ждать этого через подписку на состояние
   * значило бы городить очередь обещаний вокруг редьюсера.
   */
  const runAsync = useCallback(
    async (code?: string): Promise<ExecutionResult> => {
      dispatch({ type: "run_started" });
      touchLabBlock(blockId);
      const result = await execution.run({
        language: exercise.language,
        code: code ?? codeRef.current,
        dataset_id: exercise.dataset_id,
        session_id: `exercise-${exercise.id}`,
        timeout_ms: exercise.timeout_ms,
      });
      dispatch({ type: "run_finished", result });
      return result;
    },
    [blockId, execution, exercise.dataset_id, exercise.id, exercise.language, exercise.timeout_ms],
  );

  const checkAsync = useCallback(
    async (code?: string): Promise<CheckVerdict> => {
      checking.current?.abort();
      const controller = new AbortController();
      checking.current = controller;
      dispatch({ type: "check_started" });

      const failure: CheckVerdict = {
        verdict: "incorrect",
        score: 0,
        checks: [],
        message: "Проверка недоступна — попробуйте ещё раз через минуту.",
        hint: null,
      };

      const verdict = await api
        .checkExercise(
          {
            exercise_id: exercise.id,
            language: exercise.language,
            code: code ?? codeRef.current,
            dataset_id: exercise.dataset_id,
            result: state.result ?? undefined,
          },
          controller.signal,
        )
        .catch(() => failure);

      dispatch({ type: "check_finished", verdict });
      return verdict;
    },
    [api, exercise.dataset_id, exercise.id, exercise.language, state.result],
  );

  const run = useCallback(() => void runAsync(), [runAsync]);

  const check = useCallback(() => {
    if (!canCheck(state)) return;
    void checkAsync();
  }, [checkAsync, state]);

  const reset = useCallback(() => {
    execution.stop();
    execution.clear();
    clearDraft(exercise.id);
    dispatch({ type: "reset" });
  }, [execution, exercise.id]);

  useExerciseRegistration(api, blockId, codeRef, {
    state,
    runAsync,
    checkAsync,
    setCode,
    reset,
    stop: execution.stop,
    exercise,
  });

  const value = useMemo<ExerciseContextValue>(
    () => ({
      state: { ...state, live: execution.live, canCheck: canCheck(state) },
      actions: {
        setCode,
        run,
        stop: execution.stop,
        check,
        reset,
        revealHint: () => dispatch({ type: "hint_revealed" }),
        complete: () => dispatch({ type: "completed" }),
      },
      meta: { exercise, labels, locale, blockId },
    }),
    [
      blockId,
      check,
      execution.live,
      execution.stop,
      exercise,
      labels,
      locale,
      reset,
      run,
      setCode,
      state,
    ],
  );

  return <ExerciseContext value={value}>{children}</ExerciseContext>;
}
