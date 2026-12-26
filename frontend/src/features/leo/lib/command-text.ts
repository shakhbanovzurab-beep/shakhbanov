/**
 * Слова исполнения команд агента: вопросы читателю и квитанции модели.
 *
 * Вопросы читает человек — на языке страницы, с которой он говорит с Leo.
 * Квитанции читает модель, но и они на языке страницы: модель пересказывает
 * их читателю, и русская квитанция на английской версии оборачивалась бы
 * русскими словами в английском ответе.
 *
 * Не словарь интерфейса: здесь фразы с подстановками, а словарь держит
 * готовые строки.
 */

import type { Locale } from "@/shared/api/types";

const RU = {
  yes: "Да",
  no: "Отмена",
  declined: "читатель не разрешил",
  noBlock: "этого блока на странице уже нет",
  unanswered: "остался без ответа",
  chose: (answer: string) => `выбрал «${answer}»`,
  noteNowhere: "заметку некуда положить: это не материал",
  noteAsk: "Сохранить это в ваши заметки?",
  noteSaved: "сохранил в заметки",
  noteFailed: "заметку сохранить не удалось",
  notRoute: (route: string) => `«${route}» — не маршрут этого сайта`,
  navigated: (route: string) => `перешёл на ${route}`,
  notSlug: (slug: string) => `«${slug}» — не слаг материала`,
  opened: (slug: string) => `открыл «${slug}»`,
  focused: "показал блок читателю",
  restartAsk: (title: string) => `Перезапустить ядро «${title}»? Все переменные пропадут.`,
  installAsk: (packages: string) => `Установить в песочницу: ${packages}?`,
  unknownCommand: "эта команда мне пока не знакома",
  replaceAsk: (title: string) => `Заменить код в блоке «${title}»? Ваш текущий код пропадёт.`,
  noCell: "этой ячейки в блоке нет",
  noLine: (count: number, line: number) => `в ячейке ${count} строк, строки ${line} нет`,
  deleteCellAsk: (title: string) => `Удалить ячейку из «${title}»?`,
  nothingToRestore: "я в этом блоке ничего не правил — откатывать нечего",
  resetAsk: (title: string) => `Вернуть блок «${title}» к заготовке?`,
  status: (status: string) => `статус ${status}`,
  table: (columns: string, rows: number) => `таблица: колонки ${columns}; строк ${rows}`,
  printed: (text: string) => `вывод:\n${text}`,
  verdict: (verdict: string, percent: number) => `вердикт ${verdict}, зачтено ${percent}%`,
  hint: (hint: string) => `подсказка: ${hint}`,
  shownRows: (shown: number, total: number) => `…показаны первые ${shown} из ${total}`,
  columns: (names: string) => `колонки: ${names || "таблицы нет"}`,
  missing: (names: string) => `не хватает: ${names}`,
  extra: (names: string) => `лишние: ${names}`,
  rows: (rows: number) => `строк: ${rows}`,
  rowsExpected: (rows: number, expected: number) =>
    `строк ${rows}, ждал ${expected}${rows === expected ? " — сходится" : ""}`,
};

type CommandText = typeof RU;

const EN: CommandText = {
  yes: "Yes",
  no: "Cancel",
  declined: "the reader did not allow it",
  noBlock: "this block is no longer on the page",
  unanswered: "left without an answer",
  chose: (answer) => `chose “${answer}”`,
  noteNowhere: "there is nowhere to put the note: this is not a post",
  noteAsk: "Save this to your notes?",
  noteSaved: "saved to notes",
  noteFailed: "the note could not be saved",
  notRoute: (route) => `“${route}” is not a route of this site`,
  navigated: (route) => `went to ${route}`,
  notSlug: (slug) => `“${slug}” is not a post slug`,
  opened: (slug) => `opened “${slug}”`,
  focused: "showed the block to the reader",
  restartAsk: (title) => `Restart the “${title}” kernel? All variables will be lost.`,
  installAsk: (packages) => `Install into the sandbox: ${packages}?`,
  unknownCommand: "I do not know this command yet",
  replaceAsk: (title) => `Replace the code in “${title}”? Your current code will be lost.`,
  noCell: "the block has no such cell",
  noLine: (count, line) => `the cell has ${count} lines, there is no line ${line}`,
  deleteCellAsk: (title) => `Delete the cell from “${title}”?`,
  nothingToRestore: "I have not edited this block — there is nothing to roll back",
  resetAsk: (title) => `Reset “${title}” to its starter code?`,
  status: (status) => `status ${status}`,
  table: (columns, rows) => `table: columns ${columns}; rows ${rows}`,
  printed: (text) => `output:\n${text}`,
  verdict: (verdict, percent) => `verdict ${verdict}, ${percent}% passed`,
  hint: (hint) => `hint: ${hint}`,
  shownRows: (shown, total) => `…showing the first ${shown} of ${total}`,
  columns: (names) => `columns: ${names || "no table"}`,
  missing: (names) => `missing: ${names}`,
  extra: (names) => `extra: ${names}`,
  rows: (rows) => `rows: ${rows}`,
  rowsExpected: (rows, expected) =>
    `rows ${rows}, expected ${expected}${rows === expected ? " — matches" : ""}`,
};

const TEXTS: Record<Locale, CommandText> = { ru: RU, en: EN };

/** Слова исполнения команд на языке страницы. */
export function commandText(locale: Locale): CommandText {
  return TEXTS[locale];
}
