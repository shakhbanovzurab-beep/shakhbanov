/**
 * Снимок страницы для агента.
 *
 * Собирается заново на каждый вопрос: между репликами читатель мог открыть
 * другую статью, дописать ячейку, запустить её и получить ошибку. Снимок,
 * снятый однажды, описывал бы страницу, которой уже нет.
 *
 * Результат запуска едет дайджестом, а не целиком. Полная таблица на пятьсот
 * строк и картинка в base64 раздули бы и запрос, и состояние графа, которое
 * пишется в чекпоинт после каждого шага. Агенту нужно знать, получилось ли,
 * какой формы вышли данные и на чём сломалось, — остальное остаётся здесь.
 */

import {
  activeLabBlockId,
  listLabBlocks,
  type LabBlockSnapshot,
} from "@/features/lab/lib/registry";
import type { ExecutionResult, LabOutput } from "@/features/lab/types";
import type {
  LeoBlockResult,
  LeoBlockSnapshot,
  LeoPageContext,
} from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";
import { browserLocale } from "@/shared/lib/browser-locale";

/**
 * Пометки на месте того, что словами не пересказать, — на языке страницы:
 * агент цитирует их читателю, и на английской версии русская пометка
 * просочилась бы в английский ответ.
 */
const MARKS: Record<Locale, Record<string, string>> = {
  ru: { image: "[график]", html: "[интерактивная визуализация]", widget: "[виджет]" },
  en: { image: "[chart]", html: "[interactive visualisation]", widget: "[widget]" },
};

/** Сколько текста вывода везти агенту. Столько же принимает и бэкенд. */
const MAX_PREVIEW = 2000;
const MAX_BLOCKS = 20;
const MAX_CELLS = 100;
const MAX_SELECTION = 4000;

/**
 * Что видно в выводе ячейки — словами.
 *
 * Печать и значения едут как есть. График, разметка и виджет — пометкой: сами
 * они агенту не нужны (картинку в base64 он всё равно не прочитает), но знать,
 * что они там есть, обязан. Иначе на «покажи график» он ответит, что ничего не
 * вывелось, глядя на пустую печать.
 */
function previewOf(outputs: readonly LabOutput[]): string {
  const marks = MARKS[browserLocale()];
  const text = outputs
    .map((output) => {
      if (output.type === "stream") return output.text;
      if (output.type === "value") return `${output.text}\n`;
      return output.type in marks ? `${marks[output.type]}\n` : "";
    })
    .join("");
  return text.length > MAX_PREVIEW ? `${text.slice(0, MAX_PREVIEW)}…` : text;
}

function digest(result: ExecutionResult | undefined): LeoBlockResult | null {
  if (!result) return null;

  const table = result.outputs.find((output) => output.type === "table");
  const failure = result.outputs.find((output) => output.type === "error");

  return {
    status: result.status,
    execution_count: result.execution_count ?? null,
    columns:
      table?.type === "table" ? table.columns.map((column) => column.name) : [],
    row_count: table?.type === "table" ? table.total_rows : 0,
    preview: previewOf(result.outputs),
    error:
      failure?.type === "error" ? `${failure.ename}: ${failure.evalue}` : null,
  };
}

/**
 * Снимок одного блока в том виде, в каком его понимает агент.
 *
 * Отдаётся наружу, потому что нужен не только начальному снимку страницы: с
 * каждой квитанцией уезжает свежий снимок затронутого блока (§4.2). Собирать
 * его вторым способом значило бы завести две правды об одном и том же.
 */
export function readBlockSnapshot(block: LabBlockSnapshot): LeoBlockSnapshot {
  return {
    id: block.id,
    kind: block.kind,
    title: block.title,
    language: block.language,
    dataset_id: block.datasetId ?? null,
    exercise: block.exercise ?? null,
    code: block.code,
    cells: (block.cells ?? []).slice(0, MAX_CELLS).map((cell) => ({
      id: cell.id,
      kind: cell.kind,
      source: cell.source,
      executed: cell.executed,
    })),
    phase: block.phase ?? null,
    last_result: digest(block.lastResult),
  };
}

/** Что читатель выделил на странице, если выделил. */
function selectionOf(): string | null {
  const selected = globalThis.getSelection?.()?.toString().trim();
  if (!selected) return null;
  return selected.length > MAX_SELECTION
    ? selected.slice(0, MAX_SELECTION)
    : selected;
}

type PageFacts = {
  route: string;
  articleSlug?: string;
  articleTitle?: string;
  seriesSlug?: string;
  course?: string;
};

/**
 * Снимает состояние страницы целиком.
 *
 * Блоки приходят из реестра — единственного места, которое знает, что стоит на
 * странице. Панель Leo и блоки живут в разных ветках дерева, и общего
 * провайдера над ними нет.
 */
export function readPageContext(facts: PageFacts): LeoPageContext {
  return {
    route: facts.route,
    article_slug: facts.articleSlug ?? null,
    article_title: facts.articleTitle ?? null,
    series_slug: facts.seriesSlug ?? null,
    course: facts.course ?? null,
    blocks: listLabBlocks().slice(0, MAX_BLOCKS).map(readBlockSnapshot),
    active_block_id: activeLabBlockId(),
    selection: selectionOf(),
  };
}
