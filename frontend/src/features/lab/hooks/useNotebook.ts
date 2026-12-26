"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";

import { useLabApi } from "../api/LabApiProvider";
import { execute, resultOf } from "../lib/execute";
import { runProbe } from "../lib/inspect";
import {
  type CellSeed,
  cleared,
  inserted,
  moved,
  type NotebookCell,
  NOTHING,
  withKind,
  without,
} from "../lib/notebook-cells";
import type { Probe } from "../lib/registry";
import type { ExecutionResult, LabLanguage } from "../types";

/**
 * Ячейки ноутбука и их выполнение.
 *
 * Состояние ноутбука — это список ячеек и результат каждой; всё остальное
 * (порядок, добавление, удаление, запуск подряд) — операции над этим списком.
 * Держать их здесь, а не в компоненте, важно из-за очереди: «выполнить всё»
 * запускает ячейки по одной и останавливается на первой упавшей — ровно как
 * ядро Jupyter, — и эта логика не должна жить в разметке.
 */

/**
 * Ячейки ноутбука.
 *
 * Идентификаторы строятся от `useId` этого ноутбука, а не от счётчика на
 * модуль: счётчик на сервере и в браузере считает по-разному, и подписи
 * ячеек расходились между разметкой и гидратацией. Заодно два ноутбука на
 * одной странице перестают делить нумерацию.
 */
export function useNotebook(language: LabLanguage, seeds: CellSeed[], datasetId?: string) {
  const api = useLabApi();
  const prefix = useId();
  // Счётчик новых ячеек: продолжает нумерацию после начальных.
  const created = useRef(seeds.length);
  const [cells, setCells] = useState<NotebookCell[]>(() =>
    seeds.map((seed, index) => ({
      id: `${prefix}c${index}`,
      kind: seed.kind,
      source: seed.source,
      result: null,
      isRunning: false,
      live: NOTHING,
    })),
  );
  const [isBusy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  // Сессия живёт столько же, сколько ноутбук: переменные ячеек общие, и
  // перезапуск ядра — это смена сессии, а не перезагрузка страницы.
  //
  // Состояние, а не ссылка: имя сессии видно снаружи — по нему виджеты
  // отвечают в то же ядро, — а значит, его смена обязана перерисовать тех,
  // кто им пользуется.
  const [session, setSession] = useState(`notebook-${prefix}`);
  const sessionRuns = useRef(0);

  const makeCell = useCallback(
    (kind: NotebookCell["kind"], source: string): NotebookCell => {
      created.current += 1;
      return {
        id: `${prefix}c${created.current}`,
        kind,
        source,
        result: null,
        isRunning: false,
        live: NOTHING,
      };
    },
    [prefix],
  );

  useEffect(() => () => running.current?.abort(), []);

  /**
   * Тексты ячеек — синхронно.
   *
   * Состояние обновится только к следующей отрисовке, а чат Leo присылает
   * «впиши» и «запусти» подряд: между ними React перерисоваться не успевает, и
   * запуск брал прежнее содержимое ячейки. Ссылка обновляется в самом
   * обработчике правки, поэтому запуск всегда видит написанное.
   */
  const sources = useRef<Map<string, string> | null>(null);

  /** Карта создаётся при первом обращении: на каждой отрисовке — незачем. */
  function sourceMap(): Map<string, string> {
    sources.current ??= new Map();
    return sources.current;
  }

  const patch = useCallback((id: string, change: Partial<NotebookCell>) => {
    setCells((current) =>
      current.map((cell) => (cell.id === id ? { ...cell, ...change } : cell)),
    );
  }, []);

  const setSource = useCallback(
    (id: string, source: string) => {
      sourceMap().set(id, source);
      patch(id, { source });
    },
    [patch],
  );

  // Свежий список ячеек: обработчики читают его в момент вызова, а не тот,
  // что был при их создании. Иначе очередь «выполнить всё» работала бы с
  // ячейками, снятыми до первого же изменения состояния. Запись идёт
  // эффектом — во время отрисовки ссылки трогать нельзя.
  const latest = useRef(cells);
  useEffect(() => {
    latest.current = cells;
  }, [cells]);

  const runCell = useCallback(
    async (id: string): Promise<ExecutionResult | null> => {
      const cell = latest.current.find((item) => item.id === id);
      if (!cell || cell.kind !== "code") return null;
      const source = sourceMap().get(id) ?? cell.source;
      if (source.trim() === "") return null;

      const controller = new AbortController();
      running.current = controller;
      patch(id, { isRunning: true, result: null, live: NOTHING });

      try {
        const result = await execute(
          api,
          {
            language,
            code: source,
            dataset_id: datasetId,
            session_id: session,
            // Ячейки делят ядро: переменные предыдущих видны следующим.
            keep_state: true,
          },
          controller.signal,
          (output) =>
            setCells((current) =>
              current.map((cell) =>
                cell.id === id ? { ...cell, live: [...cell.live, output] } : cell,
              ),
            ),
        );
        patch(id, { isRunning: false, result, live: NOTHING });
        return result;
      } catch (error) {
        // Сбой показывается ячейкой, а не пустотой: раньше отказ по квоте
        // молча снимал признак счёта, и ноутбук выглядел так, будто кнопку
        // не нажимали.
        const result = resultOf(error);
        patch(id, { isRunning: false, result, live: NOTHING });
        return result;
      } finally {
        if (running.current === controller) running.current = null;
      }
    },
    [api, datasetId, language, patch, session],
  );

  /**
   * Служебный осмотр: спрашивает ядро, не создавая ячейки.
   *
   * Leo нужно знать, что лежит в переменной, а узнать это можно только у
   * того, кто её держит. Запуск идёт в ту же сессию — иначе он смотрел бы в
   * чужое, пустое ядро, — но состояние ноутбука не трогает: ни ячеек, ни
   * признака занятости, ни панели вывода. Читатель этого запуска не видит, и
   * видеть не должен: это работа агента, а не его.
   */
  const probe = useCallback(
    async (request: Probe): Promise<ExecutionResult | null> =>
      runProbe(
        api,
        { language, datasetId, sessionId: session, keepState: true },
        request,
      ),
    [api, datasetId, language, session],
  );

  /** Выполняет ячейки подряд и возвращает, сколько успело отработать. */
  const runAll = useCallback(async (): Promise<{ ran: number; failed: boolean }> => {
    setBusy(true);
    let ran = 0;
    let failed = false;
    try {
      for (const cell of latest.current) {
        if (cell.kind !== "code" || (sourceMap().get(cell.id) ?? cell.source).trim() === "") {
          continue;
        }
        const result = await runCell(cell.id);
        ran += 1;
        // Упавшая ячейка обрывает очередь: следующие всё равно считали бы на
        // недосчитанных переменных, и их вывод сбивал бы с толку.
        if (result && result.status !== "success") {
          failed = true;
          break;
        }
      }
    } finally {
      // Снятие занятости — в finally: иначе сбой посреди очереди оставил бы
      // ноутбук навсегда «занятым», без кнопки запуска.
      setBusy(false);
    }
    return { ran, failed };
  }, [runCell]);

  const stop = useCallback(() => {
    running.current?.abort();
    setBusy(false);
  }, []);

  /**
   * Добавляет ячейку — пустую или сразу с кодом.
   *
   * Код передаётся здесь же, а не дописывается вторым вызовом после
   * перерисовки: предложение Leo должно попасть именно в созданную ячейку, а
   * не в ту, которая окажется последней к моменту следующего кадра.
   */
  const add = useCallback(
    (kind: NotebookCell["kind"], source = "", after?: string): string => {
      // Ячейка создаётся до обновления состояния: внутри функции-обновителя
      // побочных действий быть не должно — React вправе вызвать её дважды, и
      // счётчик идентификаторов проскакивал бы номер. Заодно её
      // идентификатор можно вернуть — по нему вызывающий переводит фокус.
      const cell = makeCell(kind, source);
      sourceMap().set(cell.id, source);
      setCells((current) => inserted(current, cell, after));
      return cell.id;
    },
    [makeCell],
  );

  /**
   * Меняет вид ячейки, сохраняя её содержимое.
   *
   * Результат сбрасывается вместе с видом: вывод принадлежал коду, а после
   * смены на текст никакого кода в ячейке уже нет, и показывать вывод рядом с
   * пояснением значило бы врать о том, откуда он взялся.
   */
  const setKind = useCallback(
    (id: string, kind: NotebookCell["kind"]) => {
      setCells((current) => withKind(current, id, kind));
    },
    [],
  );

  const remove = useCallback((id: string) => {
    sourceMap().delete(id);
    setCells((current) => without(current, id));
  }, []);

  const move = useCallback((id: string, direction: -1 | 1) => {
    setCells((current) => moved(current, id, direction));
  }, []);

  const restart = useCallback(() => {
    running.current?.abort();
    // Новая сессия — новое состояние переменных на стороне исполнителя.
    sessionRuns.current += 1;
    setSession(`notebook-${prefix}-${sessionRuns.current}`);
    setCells(cleared);
    setBusy(false);
  }, [prefix]);

  // Имя сессии наружу нужно виджетам: сообщение ползунка едет в то же ядро,
  // где живёт его модель, и без имени попадать ему некуда.
  return {
    cells,
    // Занят и тогда, когда считается одна ячейка, а не только очередь целиком.
    // Иначе панель предлагала «выполнить всё» посреди счёта, кнопки
    // «Остановить» в ней не было вовсе, а индикатор ядра показывал «готово».
    isBusy: isBusy || cells.some((cell) => cell.isRunning),
    sessionId: session,
    setSource,
    runCell,
    runAll,
    probe,
    stop,
    add,
    setKind,
    remove,
    move,
    restart,
  };
}
