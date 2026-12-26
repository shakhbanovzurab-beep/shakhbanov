/** Наборы аналитики: подняты на стенде, мок показывает схему, но не считает. */

import type { DatasetSchema } from "../../../types";
import { type ColumnSpec, simpleTable } from "./schema-builders";

const ANALYTICS_NOTE =
  "Набор поднят в учебном PostgreSQL: запросы исполняются в лаборатории, мок показывает только схему.";

const RETAIL_COLUMNS: ColumnSpec[] = [
  ["invoice_no", "text", "Номер чека; префикс C — отмена"],
  ["stock_code", "text", "Код товара"],
  ["description", "text", "Название товара", { nullable: true }],
  ["quantity", "integer", "Количество; отрицательное — возврат"],
  ["invoice_date", "timestamp", "Время чека"],
  ["unit_price", "numeric(12,3)", "Цена за единицу, GBP"],
  ["customer_id", "integer", "Покупатель; пуст у четверти строк", { nullable: true }],
  ["country", "text", "Страна покупателя"],
];

export const ONLINE_RETAIL: DatasetSchema = {
  id: "online_retail",
  title: "Online Retail",
  kind: "postgres",
  engine: "PostgreSQL 17",
  note: "Транзакции британского интернет-магазина подарков за год: чеки, позиции, покупатели и страны.",
  courses: ["sql-analytics", "analytics"],
  tables: [simpleTable("transactions", "Позиции чеков", RETAIL_COLUMNS, 541909)],
  relations: [],
  objects: [],
  caveats: [
    ANALYTICS_NOTE,
    "Одна строка — позиция чека, а не заказ: заказы считаются по invoice_no.",
    "Период: с 1 декабря 2010 по 9 декабря 2011 года.",
  ],
};

export const ONLINE_RETAIL_II: DatasetSchema = {
  ...ONLINE_RETAIL,
  id: "online_retail_ii",
  title: "Online Retail II",
  note: "Тот же магазин за два года вместо одного: двадцать четыре месячные когорты.",
  tables: [simpleTable("transactions", "Позиции чеков", RETAIL_COLUMNS, 1044848)],
  caveats: [
    ANALYTICS_NOTE,
    "Одна строка — позиция чека, а не заказ: заказы считаются по invoice_no.",
    "Период: с 1 декабря 2009 по 9 декабря 2011 года.",
    "Хвост первого года обрезан по 30 ноября 2010: он дублировал начало второго.",
  ],
};

export const CLICKSTREAM: DatasetSchema = {
  id: "clickstream",
  title: "Клик-поток интернет-магазина",
  kind: "postgres",
  engine: "PostgreSQL 17",
  note: "Сессии магазина одежды с порядком кликов внутри каждой.",
  courses: ["sql-analytics", "analytics"],
  tables: [
    simpleTable("clicks", "Клики сессий", [
      ["event_date", "date", "Дата клика"],
      ["session_id", "integer", "Сессия"],
      ["click_order", "integer", "Номер клика внутри сессии"],
      ["main_category", "smallint", "Категория страницы, кодом"],
      ["clothing_model", "text", "Модель товара"],
      ["price", "integer", "Цена, USD"],
      ["country", "smallint", "Страна по IP, кодом"],
      ["page", "smallint", "Номер страницы каталога"],
    ], 165474),
  ],
  relations: [],
  objects: [],
  caveats: [
    ANALYTICS_NOTE,
    "Идентификатора покупателя между сессиями нет: воронка считается по сессиям, а не по людям.",
    "Отметки о покупке нет: воронка строится по глубине сессии.",
  ],
};

export const ONLINE_SHOPPERS: DatasetSchema = {
  id: "online_shoppers",
  title: "Сессии с исходом",
  kind: "postgres",
  engine: "PostgreSQL 17",
  note: "Сессии магазина с признаками и отметкой о покупке.",
  courses: ["sql-analytics", "analytics"],
  tables: [
    simpleTable("sessions", "Сессии с исходом", [
      ["product_related", "integer", "Просмотров карточек товара"],
      ["bounce_rates", "double precision", "Доля отказов"],
      ["exit_rates", "double precision", "Доля выходов"],
      ["page_values", "double precision", "Ценность страницы"],
      ["month", "text", "Месяц визита"],
      ["region", "smallint", "Регион, кодом"],
      ["traffic_type", "smallint", "Источник трафика, кодом"],
      ["visitor_type", "text", "Новый или возвратный"],
      ["weekend", "boolean", "Визит в выходной"],
      ["revenue", "boolean", "Покупка в этой сессии"],
    ], 12330),
  ],
  relations: [],
  objects: [],
  caveats: [
    ANALYTICS_NOTE,
    "Одна строка — сессия, а не пользователь.",
    "Десять месяцев без января и апреля: сравнивать месяцы подряд нельзя.",
  ],
};
