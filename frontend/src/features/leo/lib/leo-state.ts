import type { Block, TextBlock } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

/** Реплика диалога — это набор блоков, пришедших с бэкенда. */
export type LeoTurn = { id: string; blocks: Block[] };

/**
 * Состояние диалога.
 *
 * Поля меняются не по отдельности, а разом на каждое событие потока: пришёл
 * шаг инструмента — оборвался живой текст и сменилась строка состояния; ответ
 * собран — текст исчез, а реплика легла в список. Поэтому переходы описаны
 * редьюсером: так их видно все сразу и нельзя оставить состояние на половине.
 */
export type LeoState = {
  isOpen: boolean;
  isThinking: boolean;
  statusLabel: string;
  /**
   * Ответ, пока он ещё генерируется: `liveBlocks` уже дописаны и рисуются
   * как обычные блоки, `liveText` — незаконченный остаток. Оба пусты, когда
   * потока нет.
   */
  liveBlocks: Block[];
  liveText: string;
  turns: LeoTurn[];
  /**
   * Фрагмент статьи, прикреплённый к следующему вопросу; `null`, когда его
   * нет.
   *
   * Живёт здесь, а не в поле ввода: прикрепляет его меню выделения — оно
   * стоит посреди статьи и о панели ничего не знает, — а показывает и
   * отправляет панель. Общего у них только состояние.
   */
  attachment: string | null;
  /**
   * Диалог на стороне сервера; `null`, пока первый ответ не пришёл.
   *
   * Лежит в состоянии, а не в ref: значение уходит потребителям через
   * контекст, то есть участвует в отрисовке, а прочитанный при отрисовке ref
   * не заставит её повториться — потребители видели бы `null` до следующего
   * обновления по другой причине.
   */
  conversationId: string | null;
};

export type LeoAction =
  | { type: "opened" }
  | { type: "closed" }
  | { type: "toggled" }
  | { type: "greeted"; turn: LeoTurn }
  /** Задан новый вопрос: реплика встаёт в конец. */
  | { type: "asked"; turn: LeoTurn; status: string }
  /** Вопрос исправлен: всё, что шло после него, отбрасывается. */
  | { type: "edited"; turnId: string; turn: LeoTurn; status: string }
  /** Переспрос: ответ отбрасывается, вопрос уходит заново. */
  | { type: "retried"; index: number; status: string }
  /** Сервер назвал диалог: следующий вопрос уйдёт в него же. */
  | { type: "conversation"; id: string }
  | { type: "step"; text: string }
  | { type: "delta"; text: string }
  /** Дописанные блоки и остаток: заменяют текущее состояние потока. */
  | { type: "preview"; blocks: Block[]; tail: string }
  | { type: "answered"; turn: LeoTurn }
  /** Читатель остановил работу: сказанное остаётся, к нему приписка. */
  | { type: "stopped"; note: string }
  /** К вопросу прикреплён фрагмент статьи. */
  | { type: "attached"; fragment: string }
  /** Фрагмент снят: читатель передумал спрашивать именно о нём. */
  | { type: "detached" }
  | { type: "settled" }
  | { type: "cleared" };

/**
 * Предел длины прикреплённого фрагмента.
 *
 * Выделить можно всю статью разом, а вопрос уходит моделью в контекст — и
 * тратит его на то, что агент и так читает по слагу страницы.
 */
export const MAX_FRAGMENT = 2000;

export const INITIAL: LeoState = {
  isOpen: false,
  isThinking: false,
  statusLabel: "",
  liveBlocks: [],
  liveText: "",
  turns: [],
  attachment: null,
  conversationId: null,
};

type StreamFields = Pick<LeoState, "isThinking" | "statusLabel" | "liveBlocks" | "liveText">;

/** Состояние начатого запроса: одно и то же для вопроса, правки и переспроса. */
function thinking(status: string): StreamFields {
  return { isThinking: true, statusLabel: status, liveBlocks: [], liveText: "" };
}

export function reduce(state: LeoState, action: LeoAction): LeoState {
  switch (action.type) {
    case "opened":
      return { ...state, isOpen: true };
    case "closed":
      return { ...state, isOpen: false };
    case "toggled":
      return { ...state, isOpen: !state.isOpen };
    case "greeted":
      return state.turns.length === 0 ? { ...state, turns: [action.turn] } : state;
    case "asked":
      return {
        ...state,
        ...thinking(action.status),
        isOpen: true,
        // Фрагмент уехал вместе с вопросом: держать его дальше значило бы
        // молча приписать его и к следующему.
        attachment: null,
        turns: [...state.turns, action.turn],
      };
    case "edited": {
      const index = state.turns.findIndex((turn) => turn.id === action.turnId);
      if (index < 0) return state;
      return {
        ...state,
        ...thinking(action.status),
        turns: [...state.turns.slice(0, index), action.turn],
      };
    }
    case "retried":
      return {
        ...state,
        ...thinking(action.status),
        turns: state.turns.slice(0, action.index),
      };
    case "conversation":
      return { ...state, conversationId: action.id };
    case "step":
      // Шаг инструмента обрывает начатое: модель прервала мысль, чтобы сходить
      // за фактами, и начнёт ответ заново уже после.
      return { ...state, statusLabel: action.text, liveBlocks: [], liveText: "" };
    case "delta":
      return { ...state, liveText: state.liveText + action.text };
    case "preview":
      return { ...state, liveBlocks: action.blocks, liveText: action.tail };
    case "answered":
      return {
        ...state,
        liveBlocks: [],
        liveText: "",
        turns: [...state.turns, action.turn],
      };
    case "stopped": {
      // Сказанное до остановки не выбрасывается: агент мог успеть объяснить
      // половину, и стирать её значило бы наказать читателя за то, что он
      // передумал. Приписка отделяет сделанное от несделанного.
      const said: Block[] = [
        ...state.liveBlocks,
        ...(state.liveText.trim()
          ? [{ type: "text", role: "assistant", text: state.liveText } as TextBlock]
          : []),
        { type: "text", role: "assistant", text: action.note } as TextBlock,
      ];
      return {
        ...state,
        isThinking: false,
        statusLabel: "",
        liveBlocks: [],
        liveText: "",
        turns: [...state.turns, { id: `stopped-${Date.now()}`, blocks: said }],
      };
    }
    case "settled":
      return { ...state, isThinking: false, statusLabel: "", liveBlocks: [], liveText: "" };
    case "attached":
      return { ...state, attachment: action.fragment, isOpen: true };
    case "detached":
      return { ...state, attachment: null };
    case "cleared":
      return { ...state, turns: [], attachment: null, conversationId: null };
    default:
      return state;
  }
}

/**
 * Вопрос, на который панель ждёт ответа читателя.
 *
 * Живёт в провайдере, а не в панели: спрашивает поток ответа, рисует панель, и
 * общего у них — только он. Ответ возвращается тому, кто спросил, промисом:
 * ход агента в это время стоит на прерывании и ждёт квитанции.
 */

/** Приветствие Leo при первом открытии панели. */
export function greeting(locale: Locale): LeoTurn {
  const text: TextBlock = {
    type: "text",
    role: "assistant",
    text:
      locale === "en"
        ? "Hi. I'm Leo — I read the whole blog. I can find a post, summarise it, explain the code or compare two approaches."
        : "Привет. Я Leo — читаю весь блог целиком. Могу найти материал, собрать конспект, объяснить код из статьи или сравнить два подхода.",
  };
  return { id: "greeting", blocks: [text] };
}
