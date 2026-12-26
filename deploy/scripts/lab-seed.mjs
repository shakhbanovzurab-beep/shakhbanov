/**
 * Сборка учебной базы кинопроката в SQL.
 *
 * Данные берутся из того же модуля, которым их считает мок в браузере
 * (`frontend/src/features/lab/api/mock/datasets/cinema-data.ts`): генератор
 * там детерминированный, и импорт — единственный способ получить ровно те же
 * строки, а не похожие. Задания витрины написаны под эти данные: «фильмы 1977
 * года, которые брали в Бразилии» — факт этого набора, и стоит строкам
 * разойтись, как флагманское задание начнёт возвращать пустоту.
 *
 * Настоящий дамп dvdrental сюда не годится по той же причине: в нём
 * `release_year` — 2006 (в актуальной Pagila 2012–2017), Бразилии среди стран
 * покупателей практически нет, а у `film` вдвое больше колонок, чем объявлено
 * в контракте. Учебный срез честнее: связи и типы те же, строк меньше.
 *
 * Запуск: node deploy/scripts/lab-seed.mjs > deploy/sql/lab/10-cinema.sql
 */

import { CINEMA_TABLES, CINEMA_TABLE_NAMES } from "../../frontend/src/features/lab/api/mock/datasets/cinema-data.ts";

/**
 * Схема учебной базы.
 *
 * Типы, обязательность, ключи и пояснения повторяют объявленные во фронтенде
 * (`api/mock/datasets/index.ts`). Пояснения кладутся в COMMENT: слой знаний
 * для Leo собирается из `information_schema` и `pg_catalog`, и хранить
 * назначение таблицы отдельно от самой таблицы незачем.
 */
const SCHEMA = [
  {
    name: "country",
    note: "Страны.",
    columns: [
      ["country_id", "integer", false, "Первичный ключ страны"],
      ["country", "text", false, "Название страны — «Brazil», «Japan» и так далее"],
    ],
    primaryKey: ["country_id"],
    foreignKeys: [],
  },
  {
    name: "city",
    note: "Города.",
    columns: [
      ["city_id", "integer", false, "Первичный ключ города"],
      ["city", "text", false, "Название города"],
      ["country_id", "integer", false, "Страна"],
    ],
    primaryKey: ["city_id"],
    foreignKeys: [["country_id", "country", "country_id"]],
  },
  {
    name: "address",
    note: "Адреса покупателей и магазинов.",
    columns: [
      ["address_id", "integer", false, "Первичный ключ адреса"],
      ["address", "text", false, "Улица и дом"],
      ["district", "text", false, "Район"],
      ["city_id", "integer", false, "Город"],
      ["postal_code", "text", true, "Индекс"],
    ],
    primaryKey: ["address_id"],
    foreignKeys: [["city_id", "city", "city_id"]],
  },
  {
    name: "customer",
    note: "Покупатели. Страна покупателя выясняется цепочкой address → city → country.",
    columns: [
      ["customer_id", "integer", false, "Первичный ключ покупателя"],
      ["first_name", "text", false, "Имя"],
      ["last_name", "text", false, "Фамилия"],
      ["email", "text", false, "Почта"],
      ["address_id", "integer", false, "Адрес — через него страна"],
      ["active", "boolean", false, "Активен ли аккаунт"],
      ["create_date", "date", false, "Дата регистрации"],
    ],
    primaryKey: ["customer_id"],
    foreignKeys: [["address_id", "address", "address_id"]],
  },
  {
    name: "language",
    note: "Языки оригинала фильмов.",
    columns: [
      ["language_id", "integer", false, "Первичный ключ"],
      ["name", "text", false, "Название языка"],
    ],
    primaryKey: ["language_id"],
    foreignKeys: [],
  },
  {
    name: "film",
    note: "Фильмы каталога: год выпуска, длительность, рейтинг, цена проката.",
    columns: [
      ["film_id", "integer", false, "Первичный ключ фильма"],
      ["title", "text", false, "Название"],
      ["description", "text", true, "Краткое описание"],
      ["release_year", "integer", false, "Год выпуска — по нему фильтруют выборки"],
      ["language_id", "integer", false, "Язык оригинала"],
      ["rental_rate", "numeric(4,2)", false, "Цена проката за период"],
      ["length", "integer", true, "Длительность, минут"],
      ["rating", "text", false, "Возрастной рейтинг: G, PG, PG-13, R, NC-17"],
    ],
    primaryKey: ["film_id"],
    foreignKeys: [["language_id", "language", "language_id"]],
  },
  {
    name: "actor",
    note: "Актёры. Связаны с фильмами через film_actor.",
    columns: [
      ["actor_id", "integer", false, "Первичный ключ актёра"],
      ["first_name", "text", false, "Имя"],
      ["last_name", "text", false, "Фамилия"],
    ],
    primaryKey: ["actor_id"],
    foreignKeys: [],
  },
  {
    name: "film_actor",
    note: "Связка «фильм — актёр». Многие ко многим.",
    columns: [
      ["film_id", "integer", false, "Фильм"],
      ["actor_id", "integer", false, "Актёр"],
    ],
    primaryKey: ["film_id", "actor_id"],
    foreignKeys: [["film_id", "film", "film_id"], ["actor_id", "actor", "actor_id"]],
  },
  {
    name: "inventory",
    note: "Физические копии фильмов по магазинам: одна строка — одна копия.",
    columns: [
      ["inventory_id", "integer", false, "Копия фильма в магазине"],
      ["film_id", "integer", false, "Какой фильм"],
      ["store_id", "integer", false, "В каком магазине лежит копия"],
    ],
    primaryKey: ["inventory_id"],
    foreignKeys: [["film_id", "film", "film_id"]],
  },
  {
    name: "rental",
    note: "Факты проката. Отсюда считают спрос: страну даёт покупатель, фильм — копия.",
    columns: [
      ["rental_id", "integer", false, "Первичный ключ проката"],
      ["rental_date", "date", false, "Когда копию взяли"],
      ["return_date", "date", true, "Когда вернули; NULL — ещё на руках"],
      ["inventory_id", "integer", false, "Какую копию взяли"],
      ["customer_id", "integer", false, "Кто взял"],
      ["amount", "numeric(5,2)", false, "Сумма оплаты"],
    ],
    primaryKey: ["rental_id"],
    foreignKeys: [
      ["inventory_id", "inventory", "inventory_id"],
      ["customer_id", "customer", "customer_id"],
    ],
  },
];

const DATA = new Map(CINEMA_TABLE_NAMES.map((name, index) => [name, CINEMA_TABLES[index]]));

/** Экранирует строковый литерал по стандарту: одинарная кавычка удваивается. */
function quote(value) {
  return `'${String(value).replaceAll("'", "''")}'`;
}

function literal(value, type) {
  if (value === null || value === undefined) return "NULL";
  if (type === "boolean") return value ? "TRUE" : "FALSE";
  if (type === "integer" || type.startsWith("numeric")) return String(value);
  return quote(value);
}

function ddl(table) {
  const columns = table.columns.map(
    ([name, type, nullable]) => `    ${name} ${type}${nullable ? "" : " NOT NULL"}`,
  );
  const constraints = [`    PRIMARY KEY (${table.primaryKey.join(", ")})`];
  for (const [column, target, targetColumn] of table.foreignKeys) {
    constraints.push(`    FOREIGN KEY (${column}) REFERENCES ${target} (${targetColumn})`);
  }
  return `CREATE TABLE ${table.name} (\n${[...columns, ...constraints].join(",\n")}\n);`;
}

function comments(table) {
  const lines = [`COMMENT ON TABLE ${table.name} IS ${quote(table.note)};`];
  for (const [name, , , note] of table.columns) {
    lines.push(`COMMENT ON COLUMN ${table.name}.${name} IS ${quote(note)};`);
  }
  return lines.join("\n");
}

function inserts(table) {
  const rows = DATA.get(table.name).rows;
  const names = table.columns.map(([name]) => name);
  const types = new Map(table.columns.map(([name, type]) => [name, type]));
  const values = rows.map(
    (row) => `  (${names.map((name) => literal(row[name], types.get(name))).join(", ")})`,
  );
  return `INSERT INTO ${table.name} (${names.join(", ")}) VALUES\n${values.join(",\n")};`;
}

const parts = [
  "-- Учебная база кинопроката: схема, данные и пояснения.",
  "--",
  "-- Файл собран deploy/scripts/lab-seed.mjs из того же генератора, которым",
  "-- считает мок в браузере. Править руками нечего: перезапустите сборщик.",
  "--",
  "-- Пояснения лежат в COMMENT, а не в отдельной таблице аннотаций: слой",
  "-- знаний для Leo читается из information_schema и pg_catalog, и назначение",
  "-- таблицы естественно хранить там же, где саму таблицу.",
  "",
  "\\set ON_ERROR_STOP on",
  "",
];

for (const table of SCHEMA) {
  parts.push(ddl(table), "", comments(table), "", inserts(table), "");
}

parts.push("ANALYZE;", "");
process.stdout.write(parts.join("\n"));
