import type { Locale } from "@/shared/api/types";
import { browserLocale } from "@/shared/lib/browser-locale";

/**
 * Служебные слова блоков лаборатории: подписи фреймов вывода, списка
 * подсказок, отказов песочницы и видов имён в автодополнении.
 *
 * Блоки стоят и в английских статьях, а эти слова рождаются там, куда язык
 * страницы пропом не доходит: в разборе кода и в ответе песочницы. Поэтому
 * язык берётся у документа — его проставил сервер по адресу страницы.
 * Отдельно от `labels.ts`: тот — подписи интерфейса, которые раздаются
 * пропами, и упёрся в предел длины файла.
 */
const RU = {
  suggestions: "Подсказки",
  html: "Интерактивная визуализация",
  widget: "Виджет",
  broken: "Связь с песочницей прервалась — запустите ячейку ещё раз.",
  unavailable: "Среда исполнения недоступна — попробуйте ещё раз через минуту.",
  function: "функция",
  class: "класс",
  import: "импорт",
  variable: "переменная",
  builtin: "встроенное",
  library: "библиотека",
};

const EN: typeof RU = {
  suggestions: "Suggestions",
  html: "Interactive visualisation",
  widget: "Widget",
  broken: "The connection to the sandbox dropped — run the cell again.",
  unavailable: "The runtime is unavailable — try again in a minute.",
  function: "function",
  class: "class",
  import: "import",
  variable: "variable",
  builtin: "built-in",
  library: "library",
};

const TEXTS: Record<Locale, typeof RU> = { ru: RU, en: EN };

/** Слова на языке открытой страницы. */
export function chromeText(): typeof RU {
  return TEXTS[browserLocale()];
}
