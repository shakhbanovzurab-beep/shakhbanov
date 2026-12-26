/**
 * Блоки сообщения Leo.
 *
 * Типы повторяют контракт сообщений Leo.
 * Виджет не знает, что делал агент: он рисует список блоков, который
 * вернул бэкенд.
 */

export type MessageRole = "user" | "assistant";
export type ToolStatus = "ok" | "error" | "running";
export type ChartKind = "bar" | "line" | "area";

export type TextBlock = { type: "text"; role: MessageRole; text: string };

export type ToolBlock = {
  type: "tool";
  tool: string;
  note: string | null;
  status: ToolStatus;
};

/** Отрезок кода одного цвета: класс токена Pygments и его текст. */
export type CodeToken = [cls: string, text: string];

export type CodeBlock = {
  type: "code";
  lang: string;
  title: string | null;
  runtime: string | null;
  code: string;
  runnable: boolean;
  /**
   * Подсветка построчно. Бэкенд отдаёт токены, а не разметку: раскраска
   * идёт теми же классами, что и в статьях, а `code` остаётся целым для
   * копирования и запуска. `null` — язык, который подсветить нечем.
   */
  tokens: CodeToken[][] | null;
};

export type TableBlock = {
  type: "table";
  columns: string[];
  rows: (string | number | null)[][];
  note: string | null;
};

export type MathBlock = { type: "math"; latex: string; caption: string | null };

export type ChartPoint = { label: string; value: number };

export type ChartBlock = {
  type: "chart";
  kind: ChartKind;
  title: string | null;
  series: ChartPoint[];
  highlight: string | null;
};

/**
 * Выделенная цитата.
 *
 * Расширение контракта: `cite` — карточка статьи-источника, а не сам
 * приводимый текст. `source` — слаг материала, откуда цитата взята.
 */
export type QuoteBlock = {
  type: "quote";
  text: string;
  author: string | null;
  source: string | null;
};

export type CiteBlock = {
  type: "cite";
  slug: string;
  title: string;
  meta: string | null;
};

export type Block =
  | TextBlock
  | ToolBlock
  | CodeBlock
  | TableBlock
  | MathBlock
  | ChartBlock
  | QuoteBlock
  | CiteBlock;

export type MessageResponse = {
  message_id: string;
  conversation_id: string;
  blocks: Block[];
};

/**
 * Команда агента интерфейсу.
 *
 * Формы повторяют `backend/src/app/features/leo/commands.py`.
 *
 * Команды делятся на безобидные и разрушительные. Первые ничего не теряют:
 * перейти, показать блок, запустить, проверить. Вторые затирают работу
 * читателя — перезапись непустого кода, удаление ячейки, сброс блока — и
 * спрашивают подтверждения здесь, в браузере: живое состояние блока есть
 * только тут, а граф в этот момент стоит и ждёт квитанции.
 *
 * Особняком — осмотр. Он не меняет ничего, но часть его команд считает: узнать,
 * что лежит в переменной, можно только у ядра. Такой запуск идёт в ту же
 * сессию и по тем же лимитам, что у читателя, и при этом не создаёт ячеек и не
 * показывает вывода — это код агента, а не работа читателя.
 */
export type LeoCommand =
  | { type: "navigate"; route: string }
  | { type: "open_article"; slug: string }
  | { type: "focus_block"; block_id: string }
  | {
      type: "write_code";
      block_id: string;
      code: string;
      cell_id: string | null;
    }
  | {
      type: "edit_cell_range";
      block_id: string;
      cell_id: string | null;
      first_line: number;
      last_line: number;
      replacement: string;
    }
  | {
      type: "append_cell";
      block_id: string;
      kind: "code" | "text";
      source: string;
    }
  | {
      type: "insert_cell";
      block_id: string;
      after_cell_id: string | null;
      kind: "code" | "text";
      source: string;
    }
  | { type: "move_cell"; block_id: string; cell_id: string; direction: -1 | 1 }
  | { type: "stop_execution"; block_id: string }
  | { type: "restart_kernel"; block_id: string }
  | { type: "install_packages"; block_id: string; packages: string[] }
  | { type: "delete_cell"; block_id: string; cell_id: string }
  | { type: "run_block"; block_id: string; cell_id: string | null }
  | { type: "run_all"; block_id: string }
  | { type: "check_exercise"; block_id: string }
  | { type: "reset_block"; block_id: string }
  // Осмотр: ничего не меняет и подтверждения не требует. Часть команд читает
  // уже посчитанное, часть спрашивает ядро служебным запуском — без ячейки в
  // ноутбуке и без вывода читателю.
  | { type: "read_outputs"; block_id: string; cell_id: string | null }
  | { type: "describe_dataframe"; block_id: string; name: string }
  | { type: "sample_rows"; block_id: string; name: string; limit: number }
  | { type: "list_kernel_variables"; block_id: string }
  | { type: "explain_sql"; block_id: string }
  | {
      type: "compare_result";
      block_id: string;
      columns: string[];
      row_count: number | null;
    }
  | {
      type: "set_cell_kind";
      block_id: string;
      cell_id: string;
      kind: "code" | "text";
    }
  | { type: "restore_previous_code"; block_id: string }
  // Разговор: вопрос читателю посреди хода и запись в его заметки. Оба ждут
  // человека — первый ответа, второй разрешения.
  | { type: "ask_user"; question: string; options: string[] }
  | { type: "record_note"; text: string; comment: string | null };

/**
 * Квитанция о команде.
 *
 * Без неё команда не считается выполненной: агент не вправе сказать «перешёл»,
 * не получив подтверждения от той стороны, которая переходила.
 */
export type CommandOutcome = {
  ok: boolean;
  note: string;
  /**
   * Код блока после команды — у правок.
   *
   * «Что стало» знает только та сторона, которая правила: у точечной правки
   * результат на сервере не восстановить, строки склеивает клиент. Уходит в
   * журнал действий, по которому читатель видит, что именно агент поменял.
   */
  code?: string | null;
  /**
   * Свежий снимок блока после команды.
   *
   * Отвечает на другой вопрос, чем `code`: тот говорит, во что агент
   * превратил код, а этот — как выглядит блок сейчас. Без него агент
   * действовал бы по картине, снятой в начале хода, — той самой, которую он
   * сам и поменял: дописанной ячейки в ней нет, запущенная выглядит
   * невыполненной.
   */
  block?: LeoBlockSnapshot | null;
};

/** События SSE-потока. */
export type StreamEvent =
  | { event: "conversation"; conversation_id: string }
  | { event: "step"; text: string }
  /** Кусок текста ответа: приходит по мере генерации, до готовых блоков. */
  | { event: "delta"; text: string }
  /**
   * Ответ в том виде, в каком он собран сейчас: `blocks` уже дописаны и
   * рисуются блоками, `tail` — незаконченный остаток. Оба поля заменяют
   * предыдущее состояние, а не дополняют его.
   */
  | { event: "preview"; blocks: Block[]; tail: string }
  | { event: "block"; block: Block }
  /**
   * Что интерфейс должен выполнить. После этого события поток замолкает: ход
   * остановлен и ждёт квитанции. Продолжение приходит отдельным потоком.
   */
  | { event: "command"; call_id: string; command: LeoCommand }
  | { event: "done"; message_id: string };

/**
 * График из matplotlib: base64 без префикса `data:`.
 *
 * Только вывод запуска, а не блок сообщения: картинку рисует песочница, а
 * модель для графика отдаёт данные блоком `chart`. Поэтому в `Block` её нет.
 */
export type RunImage = {
  type: "image";
  mime: "image/png" | "image/svg+xml";
  data: string;
};

/** Что запуск возвращает помимо текста: датафрейм или картинку. */
export type RunArtifact = Extract<Block, { type: "table" }> | RunImage;

export type RunResult = {
  status: "ok" | "error" | "timeout" | "unavailable";
  stdout: string;
  elapsed_ms: number;
  artifacts: RunArtifact[];
};

export type ThreadSummary = {
  id: string;
  title: string | null;
  updated_at: string;
  total_tokens: number;
};

/** Блок сворачивается по умолчанию, если строк больше двенадцати. */
export const COLLAPSE_AFTER_LINES = 12;

// --- Что агент видит на странице ------------------------------------------

/**
 * Дайджест последнего запуска блока.
 *
 * Не сам результат: полная таблица и картинки агенту не едут — они раздули бы
 * и запрос, и состояние графа, которое пишется в чекпоинт после каждого шага.
 * Здесь ровно то, по чему принимается решение: получилось или упало, какой
 * формы вышли данные и на чём именно сломалось.
 */
export type LeoBlockResult = {
  status: "success" | "error" | "timeout" | "cancelled";
  execution_count: number | null;
  columns: string[];
  row_count: number;
  preview: string;
  error: string | null;
};

export type LeoCellView = {
  id: string;
  kind: "code" | "text";
  source: string;
  /** Выполнялась ли ячейка в текущем ядре: переменная из неё уже существует. */
  executed: boolean;
};

export type LeoExerciseBrief = {
  id: string;
  title: string;
  statement: string;
  requirements: string[];
};

/** Блок страницы в том виде, в каком его получает агент. Регистр — снаружный. */
export type LeoBlockSnapshot = {
  id: string;
  kind: "exercise" | "notebook" | "console";
  title: string;
  language: "python" | "sql" | "pyspark";
  dataset_id: string | null;
  exercise: LeoExerciseBrief | null;
  code: string;
  cells: LeoCellView[];
  phase: string | null;
  last_result: LeoBlockResult | null;
};

/**
 * Страница, с которой пришёл вопрос.
 *
 * Собирается заново на каждый вопрос: между репликами читатель мог открыть
 * другую статью, дописать ячейку, запустить и получить ошибку. Снимок с
 * прошлого хода описывал бы страницу, которой уже нет.
 */
export type LeoPageContext = {
  route: string;
  article_slug: string | null;
  article_title: string | null;
  series_slug: string | null;
  course: string | null;
  blocks: LeoBlockSnapshot[];
  active_block_id: string | null;
  selection: string | null;
};
