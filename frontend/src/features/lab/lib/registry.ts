/**
 * Реестр интерактивных блоков страницы.
 *
 * Leo живёт в одном месте — в чате, — а управлять должен всем, что стоит на
 * странице: писать код в редактор, запускать, проверять решение, добавлять и
 * удалять ячейки. Чтобы чат не знал устройства каждого блока, блоки сами
 * встают на учёт и отдают наружу одинаковый набор действий.
 *
 * Реестр живёт на модуле, а не в контексте React: блоки и панель Leo стоят в
 * разных ветках дерева — блок в теле статьи, панель в макете сайта, — и общего
 * провайдера над ними нет. Когда команды начнёт присылать бэкенд, поменяется
 * только источник команд: их исполнение уже здесь.
 */

import type {
  CheckVerdict,
  ExecutionResult,
  ExercisePhase,
  LabLanguage,
} from "../types";

export type LabBlockKind = "exercise" | "notebook" | "console";

/**
 * Что осматривать служебным запуском.
 *
 * Имя — идентификатор, а не выражение: его проверила схема на бэкенде, и
 * произвольный код в песочницу читателя отсюда не попадёт. Сам служебный код
 * складывается в `lib/inspect.ts` по языку блока.
 */
export type Probe =
  | { kind: "describe"; name: string }
  | { kind: "sample"; name: string; limit: number }
  | { kind: "variables" }
  | { kind: "explain" };

/** Ячейка ноутбука в том виде, в каком её видит агент. */
export type LabCellView = {
  id: string;
  kind: "code" | "text";
  source: string;
  /**
   * Выполнялась ли ячейка в текущем ядре.
   *
   * Ядро держит состояние: переменная из выполненной ячейки существует, из
   * невыполненной — нет. Без этого признака Leo ссылался бы на `df`, которого
   * в ядре ещё не создавали.
   */
  executed: boolean;
};

/** Всё, что агент знает о блоке, не заглядывая в его внутренности. */
export type LabBlockSnapshot = {
  id: string;
  kind: LabBlockKind;
  title: string;
  language: LabLanguage;
  datasetId?: string;
  /** Условие задания. У ноутбука и консоли его нет. */
  exercise?: {
    id: string;
    title: string;
    statement: string;
    requirements: string[];
  };
  /** Код блока: у ноутбука — все ячейки подряд. */
  code: string;
  cells?: LabCellView[];
  phase?: ExercisePhase;
  lastResult?: ExecutionResult;
};

/**
 * Команда блоку.
 *
 * Набор намеренно мелкий: составные сценарии вроде «реши задание» собираются
 * из этих команд слоем, который разговаривает с читателем, а блок остаётся
 * исполнителем без собственных намерений.
 */
export type LabCommand =
  | { type: "write"; blockId: string; code: string; cellId?: string }
  | {
      type: "append_cell";
      blockId: string;
      kind: "code" | "text";
      source: string;
    }
  | {
      type: "insert_cell";
      blockId: string;
      afterCellId?: string;
      kind: "code" | "text";
      source: string;
    }
  | { type: "move_cell"; blockId: string; cellId: string; direction: -1 | 1 }
  | { type: "delete_cell"; blockId: string; cellId: string }
  | { type: "run"; blockId: string; cellId?: string }
  | { type: "run_all"; blockId: string }
  | { type: "check"; blockId: string }
  | { type: "stop"; blockId: string }
  | { type: "restart"; blockId: string }
  | { type: "install"; blockId: string; packages: string[] }
  | { type: "reset"; blockId: string }
  // Осмотр. Ничего не меняет: первая команда читает то, что уже посчитано,
  // вторая спрашивает ядро служебным запуском без ячейки в ноутбуке.
  | { type: "outputs"; blockId: string; cellId?: string }
  | { type: "probe"; blockId: string; probe: Probe }
  | {
      type: "set_kind";
      blockId: string;
      cellId: string;
      kind: "code" | "text";
    };

/** Что получилось у команды: коротко для человека и подробно для разбора. */
export type LabCommandOutcome = {
  ok: boolean;
  /** Отчёт в одну строку: его Leo и пересказывает читателю. */
  note: string;
  result?: ExecutionResult;
  verdict?: CheckVerdict;
};

export type LabBlockHandle = {
  snapshot: () => LabBlockSnapshot;
  execute: (command: LabCommand) => Promise<LabCommandOutcome>;
};

const blocks = new Map<string, LabBlockHandle>();

/**
 * Блок, с которым читатель работал последним.
 *
 * Нужен, чтобы «запусти» без уточнений попадало туда, куда человек только что
 * смотрел. На странице с пятью заданиями это единственный способ понять, о
 * каком из них речь, не переспрашивая.
 */
let active: string | null = null;

export function registerLabBlock(
  id: string,
  handle: LabBlockHandle,
): () => void {
  blocks.set(id, handle);
  if (active === null) active = id;

  return () => {
    blocks.delete(id);
    if (active === id) active = blocks.keys().next().value ?? null;
  };
}

/** Отмечает блок как текущий: вызывается при правке кода и запуске. */
export function touchLabBlock(id: string): void {
  if (blocks.has(id)) active = id;
}

export function listLabBlocks(): LabBlockSnapshot[] {
  return [...blocks.values()].map((handle) => handle.snapshot());
}

export function activeLabBlockId(): string | null {
  return active;
}

/** Выполняет команду. Блока может уже не быть на странице — это не сбой. */
export async function runLabCommand(
  command: LabCommand,
): Promise<LabCommandOutcome> {
  const handle = blocks.get(command.blockId);
  if (!handle) return { ok: false, note: "блок больше не открыт" };
  touchLabBlock(command.blockId);
  return handle.execute(command);
}

/**
 * Показывает блок читателю и делает его текущим.
 *
 * Блок находится по атрибуту, а не по ссылке: он живёт в другой ветке дерева,
 * и тянуть ссылку через провайдеры значило бы перерисовывать редактор на
 * каждое обращение Leo. Идентификатор приходит из `useId`, а там двоеточия —
 * без экранирования такой селектор невалиден и молча ничего не находит.
 *
 * Возвращает `false`, если блока на странице уже нет: агент обязан узнать об
 * этом и сказать читателю, а не отчитаться о несделанном.
 */
export function focusLabBlock(id: string): boolean {
  if (!blocks.has(id)) return false;
  touchLabBlock(id);
  document
    .querySelector(`[data-lab-block="${CSS.escape(id)}"]`)
    ?.scrollIntoView({ behavior: "smooth", block: "center" });
  return true;
}

/**
 * Останавливает счёт во всех блоках страницы.
 *
 * Нужно отмене хода агента: читатель нажал «Стоп» в панели, а считается его
 * ячейка — и остановиться должно всё, что агент завёл. Рассылается всем, а не
 * одному: агент за ход мог запустить несколько блоков, а остановка блока,
 * который и так стоит, ничего не делает.
 */
export function stopLabBlocks(): void {
  for (const [id, handle] of blocks) {
    void handle.execute({ type: "stop", blockId: id });
  }
}
