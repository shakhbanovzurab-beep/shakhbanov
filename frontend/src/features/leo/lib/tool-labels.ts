/**
 * Человеческие названия инструментов.
 *
 * В следе хода читатель видит не имя функции, а то, что Leo делал:
 * `search_blog` — «Поиск по блогу», `read_article` — «Читаю статью».
 * Имя инструмента — это внутренний контракт бэкенда и модели, и в чате оно
 * не значит ничего: читатель не вызывает эти функции и не может их искать.
 *
 * Название, которого здесь нет, показывается как есть, моноширинным: новый
 * инструмент на бэкенде не должен пропадать из следа, пока его не перевели.
 */

import type { Locale } from "@/shared/api/types";

const ru: Record<string, string> = {
  // Материалы блога
  search_blog: "Поиск по блогу",
  read_article: "Читаю статью",
  get_article_section: "Читаю раздел статьи",
  list_series: "Смотрю серии",
  recommend_next: "Подбираю, что читать дальше",
  explain_error_from_materials: "Ищу разбор ошибки в материалах",
  // Задания
  find_exercises: "Ищу задания",
  read_exercise: "Читаю задание",
  get_exercise: "Открываю задание",
  check_exercise: "Проверяю задание",
  // Разговор
  ask_user: "Уточняю",
  report_step: "Рассказываю о шаге",
  record_note: "Записываю заметку",
  // Тетрадь
  write_code: "Пишу код",
  edit_cell_range: "Правлю код",
  append_cell: "Добавляю блок",
  insert_cell: "Вставляю блок",
  delete_cell: "Удаляю блок",
  move_cell: "Переставляю блок",
  set_cell_kind: "Меняю тип блока",
  reset_block: "Возвращаю блок к исходному",
  restore_previous_code: "Возвращаю прежний код",
  run_block: "Запускаю блок",
  run_all: "Запускаю всю тетрадь",
  stop_execution: "Останавливаю выполнение",
  restart_kernel: "Перезапускаю ядро",
  install_packages: "Ставлю библиотеки",
  // Разбор результата
  read_outputs: "Смотрю вывод",
  read_traceback: "Разбираю ошибку",
  describe_dataframe: "Смотрю датафрейм",
  sample_rows: "Смотрю строки",
  list_kernel_variables: "Смотрю переменные",
  explain_sql: "Разбираю SQL-запрос",
  compare_result: "Сверяю результат",
  // Страница перед читателем
  get_page_context: "Смотрю страницу",
  list_blocks: "Смотрю блоки страницы",
  get_block: "Смотрю блок",
  list_datasets: "Смотрю наборы данных",
  get_dataset_schema: "Смотрю схему данных",
  // Действия в интерфейсе
  focus_block: "Перевожу к блоку",
  navigate: "Открываю страницу",
  open_article: "Открываю статью",
};

const en: Record<string, string> = {
  search_blog: "Searching the blog",
  read_article: "Reading the article",
  get_article_section: "Reading a section",
  list_series: "Browsing the series",
  recommend_next: "Picking what to read next",
  explain_error_from_materials: "Looking the error up in the posts",
  find_exercises: "Looking for exercises",
  read_exercise: "Reading the exercise",
  get_exercise: "Opening the exercise",
  check_exercise: "Checking the exercise",
  ask_user: "Asking you",
  report_step: "Reporting a step",
  record_note: "Saving a note",
  write_code: "Writing code",
  edit_cell_range: "Editing the code",
  append_cell: "Adding a cell",
  insert_cell: "Inserting a cell",
  delete_cell: "Deleting a cell",
  move_cell: "Moving a cell",
  set_cell_kind: "Changing the cell type",
  reset_block: "Resetting the cell",
  restore_previous_code: "Restoring the previous code",
  run_block: "Running the cell",
  run_all: "Running the whole notebook",
  stop_execution: "Stopping the run",
  restart_kernel: "Restarting the kernel",
  install_packages: "Installing packages",
  read_outputs: "Reading the output",
  read_traceback: "Reading the traceback",
  describe_dataframe: "Inspecting the dataframe",
  sample_rows: "Sampling rows",
  list_kernel_variables: "Listing the variables",
  explain_sql: "Reading the SQL query",
  compare_result: "Comparing the result",
  get_page_context: "Looking at the page",
  list_blocks: "Looking at the page blocks",
  get_block: "Looking at the block",
  list_datasets: "Looking at the datasets",
  get_dataset_schema: "Reading the dataset schema",
  focus_block: "Scrolling to the block",
  navigate: "Opening the page",
  open_article: "Opening the article",
};

/** Название инструмента для читателя; `null` — перевода нет. */
export function toolLabel(tool: string, locale: Locale): string | null {
  return (locale === "en" ? en : ru)[tool] ?? null;
}
