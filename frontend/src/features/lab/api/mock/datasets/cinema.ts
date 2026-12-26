/** Кинопрокат (dvdrental) и Pagila: схема, связи и оговорки; данные — в `cinema-data.ts`. */

import type { ColumnSchema, DatasetSchema, RelationSchema, TableSchema } from "../../../types";
import { CINEMA_TABLE_NAMES, CINEMA_TABLES } from "./cinema-data";
import { columns } from "./schema-builders";

const CINEMA_COLUMNS: Record<string, ColumnSchema[]> = {
  actor: columns([
    ["actor_id", "integer", "Первичный ключ актёра", { primary_key: true }],
    ["first_name", "text", "Имя"],
    ["last_name", "text", "Фамилия"],
  ]),
  film: columns([
    ["film_id", "integer", "Первичный ключ фильма", { primary_key: true }],
    ["title", "text", "Название"],
    ["description", "text", "Краткое описание", { nullable: true }],
    ["release_year", "integer", "Год выпуска — по нему фильтруют выборки"],
    ["language_id", "integer", "Язык оригинала", { references: "language.language_id" }],
    ["rental_rate", "numeric(4,2)", "Цена проката за период"],
    ["length", "integer", "Длительность, минут", { nullable: true }],
    ["rating", "text", "Возрастной рейтинг: G, PG, PG-13, R, NC-17"],
  ]),
  film_actor: columns([
    ["film_id", "integer", "Фильм", { primary_key: true, references: "film.film_id" }],
    ["actor_id", "integer", "Актёр", { primary_key: true, references: "actor.actor_id" }],
  ]),
  language: columns([
    ["language_id", "integer", "Первичный ключ", { primary_key: true }],
    ["name", "text", "Название языка"],
  ]),
  inventory: columns([
    ["inventory_id", "integer", "Копия фильма в магазине", { primary_key: true }],
    ["film_id", "integer", "Какой фильм", { references: "film.film_id" }],
    ["store_id", "integer", "В каком магазине лежит копия"],
  ]),
  rental: columns([
    ["rental_id", "integer", "Первичный ключ проката", { primary_key: true }],
    ["rental_date", "date", "Когда копию взяли"],
    ["return_date", "date", "Когда вернули; NULL — ещё на руках", { nullable: true }],
    ["inventory_id", "integer", "Какую копию взяли", { references: "inventory.inventory_id" }],
    ["customer_id", "integer", "Кто взял", { references: "customer.customer_id" }],
    ["amount", "numeric(5,2)", "Сумма оплаты"],
  ]),
  customer: columns([
    ["customer_id", "integer", "Первичный ключ покупателя", { primary_key: true }],
    ["first_name", "text", "Имя"],
    ["last_name", "text", "Фамилия"],
    ["email", "text", "Почта"],
    ["address_id", "integer", "Адрес — через него страна", { references: "address.address_id" }],
    ["active", "boolean", "Активен ли аккаунт"],
    ["create_date", "date", "Дата регистрации"],
  ]),
  address: columns([
    ["address_id", "integer", "Первичный ключ адреса", { primary_key: true }],
    ["address", "text", "Улица и дом"],
    ["district", "text", "Район"],
    ["city_id", "integer", "Город", { references: "city.city_id" }],
    ["postal_code", "text", "Индекс", { nullable: true }],
  ]),
  city: columns([
    ["city_id", "integer", "Первичный ключ города", { primary_key: true }],
    ["city", "text", "Название города"],
    ["country_id", "integer", "Страна", { references: "country.country_id" }],
  ]),
  country: columns([
    ["country_id", "integer", "Первичный ключ страны", { primary_key: true }],
    ["country", "text", "Название страны — «Brazil», «Japan» и так далее"],
  ]),
};

const CINEMA_NOTES: Record<string, string> = {
  actor: "Актёры. Связаны с фильмами через film_actor.",
  film: "Фильмы каталога: год выпуска, длительность, рейтинг, цена проката.",
  film_actor: "Связка «фильм — актёр». Многие ко многим.",
  language: "Языки оригинала фильмов.",
  inventory: "Физические копии фильмов по магазинам: одна строка — одна копия.",
  rental: "Факты проката. Отсюда считают спрос: страну даёт покупатель, фильм — копия.",
  customer: "Покупатели. Страна покупателя выясняется цепочкой address → city → country.",
  address: "Адреса покупателей и магазинов.",
  city: "Города.",
  country: "Страны.",
};

const CINEMA_RELATIONS: RelationSchema[] = [
  { from: "film_actor", to: "film", on: "film_actor.film_id = film.film_id", kind: "many-to-one" },
  { from: "film_actor", to: "actor", on: "film_actor.actor_id = actor.actor_id", kind: "many-to-one" },
  { from: "inventory", to: "film", on: "inventory.film_id = film.film_id", kind: "many-to-one" },
  { from: "rental", to: "inventory", on: "rental.inventory_id = inventory.inventory_id", kind: "many-to-one" },
  { from: "rental", to: "customer", on: "rental.customer_id = customer.customer_id", kind: "many-to-one" },
  { from: "customer", to: "address", on: "customer.address_id = address.address_id", kind: "many-to-one" },
  { from: "address", to: "city", on: "address.city_id = city.city_id", kind: "many-to-one" },
  { from: "city", to: "country", on: "city.country_id = country.country_id", kind: "many-to-one" },
];

/**
 * Собирает описание таблицы из данных: примеры строк берутся из самой базы,
 * а не пишутся руками — расходиться им тогда негде.
 */
function cinemaTables(): TableSchema[] {
  return CINEMA_TABLE_NAMES.map((name, index) => {
    const data = CINEMA_TABLES[index];
    return {
      name,
      schema: "public",
      note: CINEMA_NOTES[name],
      columns: CINEMA_COLUMNS[name],
      approx_rows: data.rows.length,
      sample: data.rows.slice(0, 3),
    };
  });
}

const CINEMA_CAVEATS = [
  "Учебный срез: строк меньше, чем в настоящей базе, но связи и типы те же.",
  "Год выпуска фильма живёт в film.release_year; у проката своей даты выпуска нет.",
  "Страна относится к покупателю, а не к фильму: цепочка rental → customer → address → city → country.",
];

export const CINEMA: DatasetSchema = {
  id: "dvdrental",
  title: "Кинопрокат (dvdrental)",
  kind: "postgres",
  engine: "PostgreSQL 16",
  note: "Прокат фильмов: каталог, копии, аренда, покупатели и их страны.",
  courses: ["sql-basics", "sql-analytics"],
  tables: cinemaTables(),
  relations: CINEMA_RELATIONS,
  objects: [],
  caveats: CINEMA_CAVEATS,
};

/** Pagila — та же схема под другим именем; учебные данные общие. */
export const PAGILA: DatasetSchema = {
  ...CINEMA,
  id: "pagila",
  title: "Pagila",
  note: "Порт Sakila на PostgreSQL. Схема совпадает с кинопрокатом.",
};
