/**
 * Подписи лаборатории.
 *
 * Живут внутри фичи, а не в общем словаре: их полсотни, они нужны только
 * здесь, и вертикальный срез требует, чтобы модуль вёз своё с собой. Форма
 * повторяет общий словарь — два объекта и выбор по языку, — поэтому перенос
 * в него, если он понадобится, будет копированием, а не переписыванием.
 */

import type { Locale } from "@/shared/api/types";

import type { ExercisePhase, LabLanguage, RunStatus } from "../types";

const ru = {
  // Панель запуска
  run: "Запустить",
  runHint: "Ctrl + Enter",
  stop: "Остановить",
  reset: "Начать заново",
  check: "Проверить",
  checking: "Проверяем…",
  running: "Выполняется…",
  copy: "Скопировать код",
  copied: "Скопировано",
  format: "Формат",

  // Результат
  resultTitle: "Результат",
  emptyResult: "Запустите код — здесь появится результат.",
  emptyRows: "Запрос выполнен, но не вернул ни одной строки.",
  rows: "строк",
  shownOf: "показано {n} из {total}",
  elapsed: "за {s} с",
  elapsedShort: "{s} с",
  outputTab: "Вывод",
  tableTab: "Таблица",
  errorTab: "Ошибка",
  answer: "Ответить",
  waitingInput: "Ячейка ждёт ответа",

  // Задание
  task: "Задание",
  requirements: "Что должно получиться",
  hints: "Подсказки",
  hintOpen: "Открыть подсказку",
  hintsLeft: "осталось {n}",
  hintsAllOpen: "Все подсказки открыты",
  finish: "Завершить задание",
  finished: "Задание завершено",
  attempt: "Попытка {n}",

  // Состояния
  phase: {
    not_started: "Не начато",
    editing: "Код написан",
    running: "Выполняется",
    executed: "Выполнено",
    failed: "Ошибка выполнения",
    incorrect: "Решение неверное",
    partial: "Почти верно",
    correct: "Решение верное",
    hinted: "Открыта подсказка",
    completed: "Завершено",
  } satisfies Record<ExercisePhase, string>,

  status: {
    idle: "Готов к запуску",
    running: "Выполняется",
    success: "Готово",
    error: "Ошибка",
    timeout: "Не уложилось в лимит",
    cancelled: "Остановлено",
  } satisfies Record<RunStatus, string>,

  language: {
    python: "Python",
    sql: "SQL",
    pyspark: "PySpark",
  } satisfies Record<LabLanguage, string>,

  // Проверка
  verdictCorrect: "Задание решено",
  verdictPartial: "Почти получилось",
  verdictIncorrect: "Пока не сходится",
  checksTitle: "Что проверили",
  scoreLabel: "Выполнено {done} из {total}",

  // Данные
  dataTitle: "Данные",
  tables: "Таблицы",
  files: "Файлы",
  relations: "Связи",
  caveats: "Особенности набора",
  columnsOf: "Колонки",
  sampleRows: "Примеры строк",
  approxRows: "≈{n} строк",
  noDataset: "Датасет к заданию не подключён",

  // Ноутбук
  notebook: "Ноутбук",
  addCode: "Код",
  addText: "Текст",
  runAll: "Выполнить всё",
  restart: "Рестарт",
  foldAll: "Свернуть ячейки",
  unfoldAll: "Развернуть ячейки",
  expandCell: "Развернуть ячейку",
  deleteCell: "Удалить ячейку",
  moveUp: "Выше",
  moveDown: "Ниже",
  cellPlaceholder: "Код ячейки",
  textPlaceholder: "Заметка к разбору: markdown, списки, формулы…",
  textEdit: "Изменить заметку",
  cellHint: "Ctrl + Enter — выполнить, Shift + Enter — дальше, Alt + Enter — новая ячейка",
  kernelReady: "Подключено",
  kernelBusy: "Выполняется",
  kernelOffline: "Отключено",
  cellsCount: "ячеек: {n}",

  // Мобильный режим
  tabTask: "Задание",
  tabEditor: "Код",
  tabResult: "Результат",
  tabData: "Данные",
};

type LabLabels = typeof ru;

const en: LabLabels = {
  run: "Run",
  runHint: "Ctrl + Enter",
  stop: "Stop",
  reset: "Start over",
  check: "Check",
  checking: "Checking…",
  running: "Running…",
  copy: "Copy code",
  copied: "Copied",
  format: "Format",

  resultTitle: "Result",
  emptyResult: "Run the code — the result will appear here.",
  emptyRows: "The query ran but returned no rows.",
  rows: "rows",
  shownOf: "showing {n} of {total}",
  elapsed: "in {s} s",
  elapsedShort: "{s} s",
  outputTab: "Output",
  tableTab: "Table",
  errorTab: "Error",
  answer: "Answer",
  waitingInput: "The cell is waiting for an answer",

  task: "Exercise",
  requirements: "What it should produce",
  hints: "Hints",
  hintOpen: "Show a hint",
  hintsLeft: "{n} left",
  hintsAllOpen: "All hints are open",
  finish: "Finish exercise",
  finished: "Exercise finished",
  attempt: "Attempt {n}",

  phase: {
    not_started: "Not started",
    editing: "Code written",
    running: "Running",
    executed: "Executed",
    failed: "Runtime error",
    incorrect: "Not correct yet",
    partial: "Almost there",
    correct: "Correct",
    hinted: "Hint opened",
    completed: "Finished",
  },

  status: {
    idle: "Ready to run",
    running: "Running",
    success: "Done",
    error: "Error",
    timeout: "Timed out",
    cancelled: "Stopped",
  },

  language: { python: "Python", sql: "SQL", pyspark: "PySpark" },

  verdictCorrect: "Solved",
  verdictPartial: "Almost there",
  verdictIncorrect: "Not there yet",
  checksTitle: "What we checked",
  scoreLabel: "{done} of {total} passed",


  dataTitle: "Data",
  tables: "Tables",
  files: "Files",
  relations: "Relations",
  caveats: "About this dataset",
  columnsOf: "Columns",
  sampleRows: "Sample rows",
  approxRows: "≈{n} rows",
  noDataset: "No dataset attached to this exercise",

  notebook: "Notebook",
  addCode: "Code",
  addText: "Text",
  runAll: "Run all",
  restart: "Restart",
  foldAll: "Collapse cells",
  unfoldAll: "Expand cells",
  expandCell: "Expand the cell",
  deleteCell: "Delete cell",
  moveUp: "Move up",
  moveDown: "Move down",
  cellPlaceholder: "Cell code",
  textPlaceholder: "A note: markdown, lists, formulas…",
  textEdit: "Edit the note",
  cellHint: "Ctrl + Enter runs, Shift + Enter moves on, Alt + Enter adds a cell",
  kernelReady: "Connected",
  kernelBusy: "Running",
  kernelOffline: "Disconnected",
  cellsCount: "cells: {n}",

  tabTask: "Exercise",
  tabEditor: "Code",
  tabResult: "Result",
  tabData: "Data",
};

const DICTIONARIES: Record<Locale, LabLabels> = { ru, en };

export function getLabLabels(locale: Locale): LabLabels {
  return DICTIONARIES[locale] ?? ru;
}

/** Подставляет значения в шаблон вида «показано {n} из {total}». */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (whole, key: string) =>
    key in values ? String(values[key]) : whole,
  );
}

export type { LabLabels };
