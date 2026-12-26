/**
 * Инструменты без собственного блока на странице.
 *
 * Их видно только через другие блоки или по результату, поэтому на витрине
 * у них карточка: имя, что это и где его искать. Тексты — короткая версия
 * таблиц `docs/guides/tools.md`; расходиться с ними они не должны.
 */

export type ToolCardData = {
  code: string;
  kind: string;
  about: string;
  /** Где его увидеть — обычным текстом. */
  seen?: string;
  /** Чем запустить — строкой команды. */
  command?: string;
};

export const EXECUTORS: readonly ToolCardData[] = [
  {
    code: "Удав",
    kind: "исполнитель · Python",
    about: "Настоящий CPython в контейнере без сети и без данных. Данные получает только через Мост.",
    seen: "Виден в Пульте, Тетради, Зачёте и Пуске на Python.",
  },
  {
    code: "Архив",
    kind: "исполнитель · SQL",
    about: "SQL на учебном PostgreSQL, только чтение. Единственный, кто видит данные напрямую.",
    seen: "Виден в Пульте, Зачёте и Пуске на SQL; в Тетради — через Мост.",
  },
  {
    code: "Искра",
    kind: "исполнитель · PySpark",
    about: "Spark на одном ядре в отдельном контейнере, читает озеро lab-lake. Пуск её не запускает.",
    seen: "Виден в Пульте, Тетради и Зачёте на PySpark.",
  },
  {
    code: "Макет",
    kind: "исполнитель · в браузере",
    about: "Интерпретаторы трёх языков на TypeScript: разработка и тесты без сервера. Эталон поведения остальных.",
    seen: "Включается сборкой с LAB_API=mock. На проде не работает.",
  },
  {
    code: "Полка",
    kind: "данные · каталог наборов",
    about: "Учебные наборы: dvdrental, pagila, online_retail, clickstream, online_shoppers, lab-lake и другие.",
    seen: "Видна в схеме набора у Пульта и Тетради; параметр dataset блока.",
  },
];

export const PIPELINE: readonly ToolCardData[] = [
  {
    code: "Типография",
    kind: "выпуск · публикация статьи",
    about: "Единственный путь статьи на сайт: кэш, переиндексация, сверка Гонца. Быстрая и бесплатная.",
    command: "deploy/scripts/publish.sh content/posts/имя.md",
  },
  {
    code: "Диктор",
    kind: "выпуск · озвучка",
    about: "Синтез речи и аудит каждого куска судьёй. Стоит денег, поэтому Типография его не запускает.",
    command: "deploy/scripts/voice.sh content/posts/имя.md",
  },
  {
    code: "Глашатай",
    kind: "выпуск · новостная машина",
    about: "Сам находит, оценивает, пишет и выпускает новости. Выключен, пока NEWS_ENABLED=false.",
    command: "deploy/scripts/news.sh status | run | publish",
  },
  {
    code: "Гонец",
    kind: "выпуск · IndexNow",
    about: "Сообщает Bing и Яндексу только об изменившихся адресах карты сайта. Больше 50 за раз — только руками.",
    command: "deploy/scripts/indexnow.sh status | plan | sync | seed | forget",
  },
  {
    code: "КПП",
    kind: "выпуск · приёмка",
    about: "python-doctor, mypy, pytest, react-doctor, длина файлов, заголовки, бюджет размера. Только пропускает или нет.",
    command: "deploy/scripts/gates.sh [backend | frontend | content]",
  },
  {
    code: "Отгрузка",
    kind: "выпуск · выкат в прод",
    about: "КПП → push → выкатка → Типография для изменившихся статей. Единственная команда выката.",
    command: "deploy/scripts/release.sh",
  },
];
