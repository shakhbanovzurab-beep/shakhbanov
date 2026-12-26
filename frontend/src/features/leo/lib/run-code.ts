import type { RunResult } from "@/features/leo/types";

/** Запуск кода из блока в песочнице Leo. */

/** Ответ песочницы или причина, по которой его нет. */
function failure(text: string): RunResult {
  return { status: "error", stdout: text, elapsed_ms: 0, artifacts: [] };
}

/**
 * Запускает код в песочнице.
 *
 * Живёт вне компонента: перерисовки этот код не касается, а внутри он
 * складывался с состоянием кнопок в одну длинную функцию.
 */
export async function execute(
  lang: string,
  code: string,
  signal: AbortSignal,
  labels: { failed: string; stopped: string },
): Promise<RunResult> {
  try {
    const response = await fetch("/api/v1/leo/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang, code }),
      signal,
    });
    if (!response.ok) return failure(labels.failed);
    return (await response.json()) as RunResult;
  } catch (error) {
    // Остановку показываем как остановку, а не как сбой: читатель нажал
    // кнопку сам и ошибки не ждёт.
    const stopped = error instanceof DOMException && error.name === "AbortError";
    return failure(stopped ? labels.stopped : labels.failed);
  }
}
