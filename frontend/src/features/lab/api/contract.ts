/**
 * Контракт лаборатории с бэкендом.
 *
 * Единственная точка, через которую интерфейс достаёт данные и запускает код.
 * Реализаций две: мок для разработки и HTTP поверх будущего API. Компоненты
 * получают её через контекст и не знают, какая из них подставлена, — поэтому
 * подключение настоящей песочницы не потребует правок в разметке.
 *
 * Все методы принимают `AbortSignal`: отмена долгого запуска — обязательная
 * часть учебного сценария, а не необязательное улучшение.
 */

import type {
  CheckRequest,
  CheckVerdict,
  CommRequest,
  DatasetSchema,
  DatasetSummary,
  ExecuteRequest,
  ExecutionResult,
  ExerciseDefinition,
  InputAccepted,
  InputRequest,
  LabLeoReply,
  LabLeoRequest,
  LabOutput,
} from "../types";

/**
 * Порция вывода в потоке исполнения.
 *
 * Долгие задачи (Spark, обучение модели) обязаны показывать вывод по мере
 * появления. Метод потока необязателен: реализация без него исполняет код
 * одним запросом, а интерфейс сам решает, чем воспользоваться.
 */
export type ExecutionChunk =
  | { event: "started"; execution_count: number | null }
  | { event: "output"; output: LabOutput }
  | { event: "done"; result: ExecutionResult };

export type LabApi = {
  /** Запускает Python в песочнице учебной сессии. */
  executeCode(
    request: ExecuteRequest,
    signal?: AbortSignal,
  ): Promise<ExecutionResult>;

  /** Выполняет SQL против учебной базы. Отдельный метод: у него свой бэкенд. */
  executeSql(
    request: ExecuteRequest,
    signal?: AbortSignal,
  ): Promise<ExecutionResult>;

  /** Запускает PySpark-задачу. Долгая по природе — почти всегда через поток. */
  executePySpark(
    request: ExecuteRequest,
    signal?: AbortSignal,
  ): Promise<ExecutionResult>;

  /**
   * Поток вывода запуска.
   *
   * Реализация вправе не поддерживать его — тогда интерфейс падает на
   * обычный `execute*`. Возвращается асинхронный итератор, а не колбэк:
   * с ним отмена и завершение выражаются языком, а не флагами.
   */
  streamExecution?(
    request: ExecuteRequest,
    signal?: AbortSignal,
  ): AsyncIterable<ExecutionChunk>;

  /**
   * Передаёт сообщение виджету в песочницу сессии.
   *
   * Вторая половина канала виджетов. Реализация вправе его не поддерживать —
   * мок, например, — и тогда виджет остаётся картинкой без обработчиков.
   */
  sendComm?(
    request: CommRequest,
    signal?: AbortSignal,
  ): Promise<ExecutionResult>;

  /**
   * Отдаёт ячейке ответ читателя на `input()`.
   *
   * Ячейка в этот момент уже считается и стоит на месте вопроса; ответ
   * продолжает её. Реализация вправе его не поддерживать — мок, например, —
   * и тогда поле ввода не показывается вовсе.
   */
  sendInput?(request: InputRequest, signal?: AbortSignal): Promise<InputAccepted>;

  /**
   * Условие задания по идентификатору.
   *
   * Задания живут в базе, а не в копии на клиенте: копия разошлась бы с ней, и
   * агент указывал бы читателю на задание, которого тот не видит. Эталонного
   * решения в ответе нет — его в схеме ответа попросту не существует.
   */
  getExercise(id: string, signal?: AbortSignal): Promise<ExerciseDefinition>;

  /** Задания курса или материала — для витрины и статьи. */
  getExercises(
    filter?: { course?: string; article?: string },
    signal?: AbortSignal,
  ): Promise<ExerciseDefinition[]>;

  /** Проверяет решение задания на стороне сервера. */
  checkExercise(
    request: CheckRequest,
    signal?: AbortSignal,
  ): Promise<CheckVerdict>;

  /** Задаёт вопрос Leo в контексте текущего задания. */
  askLeo(request: LabLeoRequest, signal?: AbortSignal): Promise<LabLeoReply>;

  /** Список датасетов, доступных курсу. */
  getAvailableDatasets(
    course?: string,
    signal?: AbortSignal,
  ): Promise<DatasetSummary[]>;

  /** Полная схема датасета: таблицы, колонки, связи, примеры строк. */
  getDatasetSchema(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<DatasetSchema>;
};

/** Выбирает метод запуска по языку: у каждого свой бэкенд, вызов — один. */
export function runFor(api: LabApi, language: ExecuteRequest["language"]) {
  if (language === "sql") return api.executeSql.bind(api);
  if (language === "pyspark") return api.executePySpark.bind(api);
  return api.executeCode.bind(api);
}
