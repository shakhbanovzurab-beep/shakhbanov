import { runFor, type LabApi } from "../api/contract";
import { LabRequestError } from "../api/http";
import type { ExecuteRequest, ExecutionResult, LabOutput } from "../types";

import { chromeText } from "./chrome-text";

/**
 * Один запуск ячейки: поток вывода, если бэкенд его отдаёт.
 *
 * Живёт отдельно от хуков, потому что запусков в лаборатории два — задание с
 * консолью и ноутбук, — и раньше они расходились: один читал поток и
 * показывал вывод по ходу счёта, другой ждал ответа целиком. Из-за этого
 * `tqdm` в ноутбуке рисовался только в конце, а цикл на минуту выглядел
 * зависшим. Теперь путь один, и правится он тоже в одном месте.
 */

/*
 * Два отказа песочницы — `broken` и `unavailable` из `chrome-text`: поток
 * кончился, не сказав «готово» (сеть или прокси оборвали ответ), или отказ
 * пришёл без объяснения — до бэкенда не дошло вовсе.
 */


function errorResult(evalue: string): ExecutionResult {
  return {
    status: "error",
    outputs: [{ type: "error", ename: "ServiceError", evalue, traceback: [] }],
    elapsed_ms: 0,
    execution_count: null,
  };
}

/**
 * Запускает код и отдаёт результат, сообщая вывод по мере появления.
 *
 * Оборванный поток не переигрывается обычным запросом. Так было, и это
 * удваивало каждый отказ: ячейка уходила на исполнение второй раз — вместе с
 * её побочными действиями, — а читатель упирался в предел частоты и получал
 * «среда недоступна» вместо настоящей причины.
 */
export async function execute(
  api: LabApi,
  request: ExecuteRequest,
  signal: AbortSignal,
  onOutput?: (output: LabOutput) => void,
): Promise<ExecutionResult> {
  if (api.streamExecution === undefined) {
    return runFor(api, request.language)(request, signal);
  }

  let last: ExecutionResult | null = null;
  for await (const chunk of api.streamExecution(request, signal)) {
    if (chunk.event === "output") onOutput?.(chunk.output);
    else if (chunk.event === "done") last = chunk.result;
  }
  return last ?? errorResult(chromeText().broken);
}

/**
 * Сбой запуска как результат ячейки.
 *
 * Отказ по квоте объясняет себя сам — «дождитесь предыдущей ячейки»,
 * «закройте лишние вкладки», — и показать вместо этого «среда недоступна»
 * значит спрятать от читателя единственное, что ему нужно знать. Остановку
 * показываем остановкой: читатель нажал сам.
 */
export function resultOf(error: unknown): ExecutionResult {
  if (error instanceof DOMException && error.name === "AbortError") {
    return { status: "cancelled", outputs: [], elapsed_ms: 0, execution_count: null };
  }
  return errorResult(error instanceof LabRequestError ? error.message : chromeText().unavailable);
}
