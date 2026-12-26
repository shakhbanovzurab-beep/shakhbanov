/**
 * Leo внутри лаборатории — заглушка на время отсутствия агента.
 *
 * Мок не притворяется умным: он разбирает вопрос по нескольким намерениям и
 * отвечает тем, что действительно знает из контекста — условием задания,
 * схемой датасета и последней ошибкой. Важно здесь другое: форма ответа. Она
 * та же, что у настоящего Leo, и когда за этим методом оказывается агент,
 * интерфейс не меняется.
 *
 * Готового кода мок не предлагает. Эталонные решения уехали в базу и наружу
 * не выходят, а собирать «примерное решение» на глазок — значит показывать
 * читателю подсказку из конца учебника, только неверную.
 */

import type { Block, TextBlock } from "@/features/leo/types";

import type { LabLeoContext, LabLeoReply, LeoCodeSuggestion } from "../../types";

import { findDataset } from "./datasets";

function text(value: string): TextBlock {
  return { type: "text", role: "assistant", text: value };
}

type Intent = "error" | "solution" | "schema" | "explain";

function detectIntent(question: string, context: LabLeoContext): Intent {
  const asked = question.toLowerCase();
  const failed = context.last_result?.status === "error";

  if (/ошибк|не работает|почему|упал|traceback|error/.test(asked) && failed) return "error";
  if (/схем|таблиц|колонк|данн|dataset|поля|structure/.test(asked)) return "schema";
  if (/как|напиши|реши|подскажи|помоги|не могу|запрос|solution/.test(asked)) return "solution";
  return failed ? "error" : "explain";
}

/** Короткий разбор ошибки: что означает и куда смотреть. */
function explainError(context: LabLeoContext): string {
  const failure = context.last_result?.outputs.find((output) => output.type === "error");
  if (!failure || failure.type !== "error") return "Последний запуск ошибок не дал.";

  const hints: Record<string, string> = {
    NameError: "Имя используется раньше, чем ему что-то присвоено — проверьте порядок строк и опечатки.",
    TypeError: "Операция применяется к значениям разных типов: где-то строка встретилась с числом.",
    ZeroDivisionError: "Делитель оказался нулём — проверьте, не пуст ли список, по которому считаете среднее.",
    IndexError: "Обращение за границу списка: индексы начинаются с нуля и кончаются на len(x) - 1.",
    KeyError: "В словаре нет такого ключа — используйте .get(ключ, значение по умолчанию).",
    SyntaxError: "Код не разобрался: чаще всего это незакрытая скобка или потерянное двоеточие.",
    SqlSyntaxError: "Запрос не разобрался — посмотрите на слово, на которое указывает сообщение.",
    SqlRuntimeError: "Запрос разобрался, но не выполнился: обычно это опечатка в имени таблицы или колонки.",
    AnalysisException: "Spark не смог построить план: колонки или пути с таким именем в датасете нет.",
  };

  const advice = hints[failure.ename] ?? "Посмотрите на строку, которую называет сообщение.";
  return `${failure.ename}: ${failure.evalue}\n\n${advice}`;
}

function describeSchema(context: LabLeoContext): Block[] {
  const dataset = context.dataset_id ? findDataset(context.dataset_id) : null;
  if (!dataset) {
    return [text("К этому заданию датасет не подключён — данные задаются прямо в коде.")];
  }

  if (dataset.kind === "s3") {
    const rows = dataset.objects.map((object) => [
      object.path,
      object.format,
      object.columns.map((column) => column.name).join(", "),
    ]);
    return [
      text(`В наборе «${dataset.title}» лежат такие файлы:`),
      { type: "table", columns: ["Путь", "Формат", "Колонки"], rows, note: dataset.note },
      text(dataset.caveats.join(" ")),
    ];
  }

  const rows = dataset.tables.map((table) => [
    table.name,
    String(table.approx_rows),
    table.columns.map((column) => column.name).join(", "),
  ]);

  return [
    text(`База «${dataset.title}». Вот её таблицы и колонки:`),
    { type: "table", columns: ["Таблица", "Строк", "Колонки"], rows, note: null },
    text(
      "Связи, которые чаще всего нужны:\n" +
        dataset.relations.map((relation) => `— ${relation.on}`).join("\n"),
    ),
  ];
}

/**
 * Разбор задания по требованиям.
 *
 * Готового решения здесь нет и быть не может: эталон живёт в базе и наружу не
 * выходит. Раньше он лежал в этом же бандле, и «объясни решение» выдавало
 * читателю ответ целиком — не разбор, а подсказку из конца учебника.
 */
function walkthrough(context: LabLeoContext): { blocks: Block[]; suggestions: LeoCodeSuggestion[] } {
  const requirements = context.exercise?.requirements ?? [];
  if (requirements.length === 0) {
    return {
      blocks: [
        text(
          "Готового решения у меня нет — задание свободное. Расскажите, что должно получиться, " +
            "и я соберу код по шагам.",
        ),
      ],
      suggestions: [],
    };
  }

  return {
    blocks: [
      text(
        `Разберём по требованиям задания:\n${requirements
          .map((item, index) => `${index + 1}. ${item}`)
          .join("\n")}`,
      ),
      text("Напишите первый шаг — я скажу, сходится ли он с требованием."),
    ],
    suggestions: [],
  };
}

export function askLeoMock(question: string, context: LabLeoContext): LabLeoReply {
  const intent = detectIntent(question, context);
  const id = `leo-${Date.now()}`;

  if (intent === "schema") {
    return { id, blocks: describeSchema(context), suggestions: [] };
  }

  if (intent === "error") {
    // Объяснение ошибки — да; готовый рабочий вариант — нет: это тот же
    // эталон, только под другим заголовком.
    return { id, blocks: [text(explainError(context))], suggestions: [] };
  }

  if (intent === "solution") {
    const { blocks, suggestions } = walkthrough(context);
    return { id, blocks, suggestions };
  }

  const dataset = context.dataset_id ? findDataset(context.dataset_id) : null;
  const where = [
    context.exercise ? `задание «${context.exercise.title}»` : null,
    dataset ? `набор «${dataset.title}»` : null,
    context.runtime ?? null,
  ]
    .filter(Boolean)
    .join(", ");

  return {
    id,
    blocks: [
      text(
        `Я вижу ${where || "ваш код"} и то, что сейчас в редакторе. Спросите про схему данных, ` +
          "попросите разобрать ошибку или подсказать решение — отвечу с кодом, который можно " +
          "сразу отправить в редактор.",
      ),
    ],
    suggestions: [],
  };
}
