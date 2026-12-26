/**
 * Реализация контракта поверх HTTP.
 *
 * Бэкенда лаборатории ещё нет — этот файл фиксирует форму будущих запросов,
 * чтобы к моменту его появления менялась одна строка в провайдере, а не
 * компоненты. Адреса продолжают схему остального API: `/api/v1/<фича>/...`.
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
} from "../types";

import { readJsonEventStream } from "@/shared/lib/sse";

import type { ExecutionChunk, LabApi } from "./contract";

const BASE = "/api/v1/lab";

/**
 * Отказ бэкенда вместе с его объяснением.
 *
 * Бэкенд отвечает не голым кодом состояния, а причиной: «дождитесь
 * предыдущей ячейки», «закройте лишние вкладки», «исчерпан часовой запас».
 * Пока эта причина отбрасывалась, читатель на любой отказ видел одно и то же
 * «среда недоступна» и не мог понять, что от него требуется.
 */
export class LabRequestError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "LabRequestError";
    this.status = status;
  }
}

/** Достаёт сообщение из конверта ошибки: `{ "error": { "message": … } }`. */
function messageOf(body: unknown): string | null {
  if (typeof body !== "object" || body === null) return null;
  const error = (body as { error?: unknown }).error;
  if (typeof error !== "object" || error === null) return null;
  const message = (error as { message?: unknown }).message;
  return typeof message === "string" && message !== "" ? message : null;
}

/** Строит ошибку запроса, предпочитая объяснение сервера коду состояния. */
async function refusal(
  response: Response,
  path: string,
): Promise<LabRequestError> {
  const body: unknown = await response.json().catch(() => null);
  return new LabRequestError(
    response.status,
    messageOf(body) ?? `lab api ${path}: ${response.status}`,
  );
}

async function post<T>(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) throw await refusal(response, path);
  return (await response.json()) as T;
}

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${BASE}${path}`, { signal });
  if (!response.ok) throw await refusal(response, path);
  return (await response.json()) as T;
}

/**
 * Читает поток исполнения в формате SSE.
 *
 * Разбор общий с потоком Leo и живёт в `shared/lib/sse`: своя копия здесь
 * теряла многострочные события и последнее событие оборванного потока.
 */
async function* readStream(
  request: ExecuteRequest,
  signal?: AbortSignal,
): AsyncIterable<ExecutionChunk> {
  const response = await fetch(`${BASE}/execute/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });
  if (!response.ok) throw await refusal(response, "/execute/stream");
  if (!response.body)
    throw new LabRequestError(response.status, "поток исполнения пуст");
  yield* readJsonEventStream<ExecutionChunk>(response.body);
}

export function createHttpLabApi(): LabApi {
  return {
    executeCode: (request, signal) =>
      post<ExecutionResult>("/execute/python", request, signal),
    executeSql: (request, signal) =>
      post<ExecutionResult>("/execute/sql", request, signal),
    executePySpark: (request, signal) =>
      post<ExecutionResult>("/execute/pyspark", request, signal),
    streamExecution: readStream,
    sendComm: (request: CommRequest, signal) =>
      post<ExecutionResult>("/comm", request, signal),
    sendInput: (request: InputRequest, signal) =>
      post<InputAccepted>("/input", request, signal),
    getExercise: (id, signal) =>
      get<ExerciseDefinition>(`/exercises/${encodeURIComponent(id)}`, signal),
    getExercises: (filter, signal) => {
      const query = new URLSearchParams();
      if (filter?.course) query.set("course", filter.course);
      if (filter?.article) query.set("article", filter.article);
      const tail = query.size > 0 ? `?${query}` : "";
      return get<ExerciseDefinition[]>(`/exercises${tail}`, signal);
    },
    checkExercise: (request: CheckRequest, signal) =>
      post<CheckVerdict>("/exercises/check", request, signal),
    askLeo: (request: LabLeoRequest, signal) =>
      post<LabLeoReply>("/leo/ask", request, signal),
    getAvailableDatasets: (course, signal) =>
      get<DatasetSummary[]>(
        `/datasets${course ? `?course=${encodeURIComponent(course)}` : ""}`,
        signal,
      ),
    getDatasetSchema: (datasetId, signal) =>
      get<DatasetSchema>(
        `/datasets/${encodeURIComponent(datasetId)}/schema`,
        signal,
      ),
  };
}
