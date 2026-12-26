/**
 * Доменные типы интерактивной лаборатории.
 *
 * Здесь описан контракт между интерфейсом и будущими сервисами исполнения:
 * песочницей Python, учебным PostgreSQL, кластером PySpark и агентом Leo.
 * Компоненты знают только эти типы — ни один из них не обращается к сети сам,
 * поэтому подмена мока на настоящий бэкенд не затрагивает разметку.
 *
 * Форма вывода намеренно повторяет модель Jupyter (`stream`, `execute_result`,
 * `display_data`, `error` и MIME-бандлы): именно её отдаёт Kernel Gateway,
 * на котором работал старый ноутбук, и ей же ложатся результаты SQL и Spark.
 */

import type { Block } from "@/features/leo/types";

/** Язык учебной среды. Список расширяется без правки компонентов. */
export type LabLanguage = "python" | "sql" | "pyspark";

/**
 * Ход выполнения.
 *
 * `timeout` и `cancelled` отделены от `error` намеренно: читателю надо
 * показать разное — «долго считалось», «вы остановили сами» и «код упал».
 */
export type RunStatus = "idle" | "running" | "success" | "error" | "timeout" | "cancelled";

/** Значение ячейки таблицы. `null` рисуется как NULL, а не как пустая строка. */
export type CellValue = string | number | boolean | null;

export type TableColumn = {
  name: string;
  /** Тип из БД или схемы датафрейма: показывается в шапке и подсказывает выравнивание. */
  type: string | null;
};

/**
 * Табличный вывод: результат SQL, `df.show()` или `DataFrame` из Python.
 *
 * `total_rows` отличается от длины `rows`, когда бэкенд обрезал выдачу:
 * учебные запросы легко возвращают миллионы строк, и таблица показывает
 * первые, честно сообщая об остальных.
 */
export type TableOutput = {
  type: "table";
  columns: TableColumn[];
  rows: CellValue[][];
  total_rows: number;
  truncated: boolean;
  /** Подпись под таблицей: имя датафрейма, план запроса, время. */
  note: string | null;
};

/** Поток stdout/stderr. Дописывается кусками, поэтому приходит отдельным типом. */
export type StreamOutput = { type: "stream"; name: "stdout" | "stderr"; text: string };

/** Значение последнего выражения ячейки — как `Out[3]` в ноутбуке. */
export type ValueOutput = { type: "value"; text: string; execution_count: number | null };

/** Ошибка исполнения с разобранным трейсбеком: строки красятся по одной. */
export type ErrorOutput = {
  type: "error";
  ename: string;
  evalue: string;
  traceback: string[];
};

/** Картинка из matplotlib: base64 без префикса data:. */
export type ImageOutput = { type: "image"; mime: "image/png" | "image/svg+xml"; data: string };

/**
 * Интерактивная визуализация: plotly, bokeh, `Styler` из pandas.
 *
 * Приезжает готовой разметкой, потому что рисует её сама библиотека — своим
 * JavaScript, своими размерами, своим взаимодействием. Показывается в
 * изолированном фрейме: разметку писал код читателя, и пускать её на
 * страницу сайта нельзя.
 */
export type HtmlOutput = { type: "html"; html: string; height: number | null };

/**
 * Готовый блок ответа Leo, переиспользованный как артефакт запуска.
 *
 * График, формула и цитата уже умеют рисоваться в панели Leo — второй
 * реализации тех же блоков в лаборатории быть не должно.
 */
export type BlockOutput = { type: "block"; block: Block };

/**
 * Место виджета в выводе ячейки.
 *
 * Сам виджет сюда не едет: он живёт моделью в ядре, а в браузере — её
 * отражением, собранным из сообщений канала. Здесь только адрес модели, чьё
 * представление нужно поставить в это место вывода.
 */
export type WidgetOutput = { type: "widget"; model_id: string };

/**
 * Сообщение канала виджета: из ядра в браузер.
 *
 * Рисовать его нечем и незачем — это служебная часть вывода. Едет вместе с
 * ним потому, что важен порядок: модель обязана появиться раньше места, где
 * её показывают.
 */
export type CommOutput = {
  type: "comm";
  msg_type: string;
  comm_id: string;
  target_name: string;
  data: Record<string, unknown>;
  metadata: Record<string, unknown>;
  /** Двоичные части в base64: JSON двоичного не носит. */
  buffers: string[];
};

/**
 * Ячейка ждёт ввода с клавиатуры.
 *
 * Приходит потоком в тот момент, когда код дошёл до `input()`: счёт стоит,
 * пока читатель не ответит. Ответ уезжает обратно отдельным запросом — канал
 * вывода односторонний, как и у виджетов.
 *
 * В готовом результате ячейки этого вывода нет, как нет там и ответа:
 * набранное видно в поле, пока ячейка считается. Печатать его ещё и в вывод —
 * значит показать `a = input()` с `print(a)` дважды подряд.
 */
export type InputOutput = { type: "input"; prompt: string };

export type LabOutput =
  | TableOutput
  | StreamOutput
  | ValueOutput
  | ErrorOutput
  | ImageOutput
  | HtmlOutput
  | WidgetOutput
  | CommOutput
  | InputOutput
  | BlockOutput;

/**
 * Сообщение виджета из браузера в ядро.
 *
 * Отдельно от запуска ячейки: код не исполняется, состояние не сбрасывается,
 * счётчик ячеек не растёт. Читатель двигает ползунок — в ядре срабатывает
 * обработчик, и его вывод возвращается тем же составом, что вывод ячейки.
 */
/**
 * Ответ читателя на `input()` — из браузера в ядро.
 *
 * Ячейка к этому времени уже считается, и её поток занят выводом: ответ едет
 * отдельным запросом и не начинает ячейку заново, а продолжает ту, что
 * остановилась на вопросе.
 */
export type InputRequest = {
  language: LabLanguage;
  session_id: string;
  text: string;
};

/**
 * Дошёл ли ответ до ячейки.
 *
 * Ячейка могла кончиться, пока читатель набирал, — тогда отвечать уже
 * некому, и поле ввода убирается, не дожидаясь продолжения.
 */
export type InputAccepted = { delivered: boolean };

export type CommRequest = {
  language: LabLanguage;
  session_id: string;
  comm_id: string;
  msg_type: "comm_msg" | "comm_close";
  data: Record<string, unknown>;
  buffers: string[];
};

/**
 * Результат одного запуска.
 *
 * `outputs` — упорядоченный список: печать, таблица и картинка идут в том
 * порядке, в каком их выдал код, как в настоящем ноутбуке.
 */
export type ExecutionResult = {
  status: Exclude<RunStatus, "idle" | "running">;
  outputs: LabOutput[];
  elapsed_ms: number;
  /** Номер запуска: рисуется как `In [7]` и переживает перезапуск ядра. */
  execution_count: number | null;
};

export type ExecuteRequest = {
  language: LabLanguage;
  code: string;
  /** Датасет, против которого исполняется код: база для SQL, бакет для Spark. */
  dataset_id?: string;
  /**
   * Идентификатор сессии исполнения: по нему нумеруются запуски и, если
   * попрошено, продолжается состояние переменных.
   */
  session_id?: string;
  /**
   * Продолжать ли состояние сессии.
   *
   * Ноутбуку это нужно: ячейки делят переменные, и вторая обязана видеть то,
   * что завела первая. Одиночному заданию — нет: каждый запуск там равен
   * запуску файла с нуля, иначе удалённая из кода переменная продолжала бы
   * жить и решение проходило бы проверку по ошибке.
   */
  keep_state?: boolean;
  /** Ограничение по времени, мс. Бэкенд вправе прислать `timeout` раньше. */
  timeout_ms?: number;
};

// --- Задания -------------------------------------------------------------

/**
 * Фаза задания.
 *
 * Перечислены все состояния из постановки. Разделение `executed` и
 * `checked_*` существенно: код может отработать без ошибок и всё равно
 * решать задачу неверно, и читателю это надо показать разными словами.
 */
export type ExercisePhase =
  | "not_started"
  | "editing"
  | "running"
  | "executed"
  | "failed"
  | "incorrect"
  | "partial"
  | "correct"
  | "hinted"
  | "completed";

/** Итог проверки одного требования задания. */
export type CheckItem = {
  id: string;
  label: string;
  passed: boolean;
  /** Почему не зачтено. У пройденной проверки пусто. */
  detail: string | null;
};

export type CheckVerdict = {
  verdict: "correct" | "partial" | "incorrect";
  /** Доля выполненных требований, 0…1. Рисуется полоской, а не числом. */
  score: number;
  checks: CheckItem[];
  message: string;
  /** Подсказка от проверяющего: куда смотреть. Не решение. */
  hint: string | null;
};

export type CheckRequest = {
  exercise_id: string;
  language: LabLanguage;
  code: string;
  dataset_id?: string;
  /** Результат последнего запуска: проверять по нему дешевле, чем считать заново. */
  result?: ExecutionResult;
};

/**
 * Учебное задание.
 *
 * Приходит с бэкендом статьи и целиком описывает интерактивный блок:
 * компонент задания не знает ни про курс, ни про предметную область.
 */
export type ExerciseDefinition = {
  id: string;
  language: LabLanguage;
  title: string;
  /** Условие задачи. Абзацы разделяются пустой строкой, `код` — обратными кавычками. */
  statement: string;
  /** Уточняющие требования: показываются списком под условием. */
  requirements: string[];
  /** Код в редакторе при первом открытии и после сброса. */
  starter_code: string;
  dataset_id?: string;
  /** Подсказки открываются по одной, по нажатию читателя. */
  hints: string[];
  /** Сколько времени даётся на запуск. Показывается в шапке панели запуска. */
  timeout_ms?: number;
  /** Курс и статья, внутри которых живёт задание. Идёт в контекст Leo. */
  course?: string;
  article_slug?: string;
};

// --- Знания о данных -----------------------------------------------------

export type ColumnSchema = {
  name: string;
  type: string;
  nullable: boolean;
  /** Роль колонки: подсказка Leo и читателю, зачем поле нужно. */
  note: string | null;
  primary_key: boolean;
  /** Внешний ключ в виде `таблица.колонка`. */
  references: string | null;
};

export type TableSchema = {
  name: string;
  schema: string;
  note: string;
  columns: ColumnSchema[];
  /** Оценка числа строк: точный `COUNT(*)` на учебных данных не нужен. */
  approx_rows: number;
  /** Несколько строк-примеров: без них Leo и читатель гадают о содержимом. */
  sample: Record<string, CellValue>[];
};

/** Связь между таблицами — то, что Leo нужно знать, чтобы собрать JOIN. */
export type RelationSchema = {
  from: string;
  to: string;
  on: string;
  kind: "one-to-many" | "many-to-one" | "many-to-many";
};

/** Файл в объектном хранилище: слой знаний PySpark. */
export type StorageObject = {
  path: string;
  format: "parquet" | "csv" | "json" | "delta";
  size_bytes: number;
  note: string;
  columns: ColumnSchema[];
  partitioned_by: string[];
};

export type DatasetKind = "postgres" | "s3";

/** Карточка датасета в списке: без схемы, чтобы список грузился одним запросом. */
export type DatasetSummary = {
  id: string;
  title: string;
  kind: DatasetKind;
  engine: string;
  note: string;
  /** Курсы, в которых датасет используется: по ним фильтруется выбор. */
  courses: string[];
};

/**
 * Полное описание датасета — будущий knowledge layer для Leo.
 *
 * Один тип и для PostgreSQL, и для S3: у первого заполнены `tables` и
 * `relations`, у второго — `objects`. Так интерфейс обзора данных и контекст
 * Leo собираются одним кодом для обоих движков.
 */
export type DatasetSchema = DatasetSummary & {
  tables: TableSchema[];
  relations: RelationSchema[];
  objects: StorageObject[];
  /** Особенности учебного набора: чего в нём нет, где данные подчищены. */
  caveats: string[];
};

// --- Leo -----------------------------------------------------------------

/**
 * Контекст, в котором Leo отвечает внутри лаборатории.
 *
 * Собирается интерфейсом на каждый вопрос: агент не хранит состояние
 * редактора и не догадывается, что читатель сейчас видит.
 */
export type LabLeoContext = {
  language: LabLanguage;
  course?: string;
  article_slug?: string;
  article_title?: string;
  exercise?: Pick<ExerciseDefinition, "id" | "title" | "statement" | "requirements">;
  dataset_id?: string;
  /** Код в редакторе на момент вопроса — вместе с ним Leo видит попытку. */
  code: string;
  /** Последний запуск: по ошибке Leo объясняет причину, не переспрашивая. */
  last_result?: ExecutionResult;
  /** Диалект/рантайм: `postgres 16`, `python 3.12`, `pyspark 3.5`. */
  runtime?: string;
};

/** Предложение кода: его читатель одной кнопкой отправляет в редактор. */
export type LeoCodeSuggestion = {
  id: string;
  language: LabLanguage;
  code: string;
  /** Чем предложение отличается от текущего кода: «исправление», «решение». */
  intent: "solution" | "fix" | "hint" | "explain";
  title: string | null;
};

export type LabLeoReply = {
  id: string;
  blocks: Block[];
  suggestions: LeoCodeSuggestion[];
};

export type LabLeoRequest = { question: string; context: LabLeoContext; conversation_id?: string };
