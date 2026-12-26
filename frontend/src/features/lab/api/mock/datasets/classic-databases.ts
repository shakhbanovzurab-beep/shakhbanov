/** Классические учебные базы без данных: Northwind, Chinook, AdventureWorks, Employees. */

import { simpleTable, stub } from "./schema-builders";

export const NORTHWIND = stub(
  "northwind",
  "Northwind",
  "PostgreSQL 16",
  "Классическая база оптовой торговли: заказы, товары, поставщики, сотрудники.",
  ["sql-basics", "sql-analytics"],
  [
    simpleTable("orders", "Заказы клиентов", [
      ["order_id", "integer", "Первичный ключ", { primary_key: true }],
      ["customer_id", "text", "Клиент", { references: "customers.customer_id" }],
      ["employee_id", "integer", "Менеджер", { references: "employees.employee_id" }],
      ["order_date", "date", "Дата заказа"],
      ["freight", "numeric(10,2)", "Стоимость доставки"],
    ], 830),
    simpleTable("order_details", "Позиции заказа", [
      ["order_id", "integer", "Заказ", { references: "orders.order_id" }],
      ["product_id", "integer", "Товар", { references: "products.product_id" }],
      ["unit_price", "numeric(10,2)", "Цена позиции"],
      ["quantity", "smallint", "Количество"],
      ["discount", "real", "Скидка долей единицы"],
    ], 2155),
    simpleTable("products", "Товары", [
      ["product_id", "integer", "Первичный ключ", { primary_key: true }],
      ["product_name", "text", "Название"],
      ["category_id", "integer", "Категория"],
      ["unit_price", "numeric(10,2)", "Цена"],
      ["discontinued", "boolean", "Снят ли с продажи"],
    ], 77),
    simpleTable("customers", "Клиенты", [
      ["customer_id", "text", "Первичный ключ", { primary_key: true }],
      ["company_name", "text", "Компания"],
      ["country", "text", "Страна"],
    ], 91),
    simpleTable("employees", "Сотрудники", [
      ["employee_id", "integer", "Первичный ключ", { primary_key: true }],
      ["last_name", "text", "Фамилия"],
      ["reports_to", "integer", "Руководитель", { nullable: true, references: "employees.employee_id" }],
    ], 9),
  ],
  [
    { from: "order_details", to: "orders", on: "order_details.order_id = orders.order_id", kind: "many-to-one" },
    { from: "order_details", to: "products", on: "order_details.product_id = products.product_id", kind: "many-to-one" },
    { from: "orders", to: "customers", on: "orders.customer_id = customers.customer_id", kind: "many-to-one" },
  ],
);

export const CHINOOK = stub(
  "chinook",
  "Chinook",
  "PostgreSQL 16",
  "Музыкальный магазин: треки, альбомы, счета и позиции продаж.",
  ["sql-basics"],
  [
    simpleTable("track", "Треки с длительностью и ценой", [
      ["track_id", "integer", "Первичный ключ", { primary_key: true }],
      ["name", "text", "Название трека"],
      ["album_id", "integer", "Альбом", { nullable: true, references: "album.album_id" }],
      ["genre_id", "integer", "Жанр", { nullable: true }],
      ["milliseconds", "integer", "Длительность"],
      ["unit_price", "numeric(10,2)", "Цена"],
    ], 3503),
    simpleTable("album", "Альбомы", [
      ["album_id", "integer", "Первичный ключ", { primary_key: true }],
      ["title", "text", "Название"],
      ["artist_id", "integer", "Исполнитель", { references: "artist.artist_id" }],
    ], 347),
    simpleTable("artist", "Исполнители", [
      ["artist_id", "integer", "Первичный ключ", { primary_key: true }],
      ["name", "text", "Имя"],
    ], 275),
    simpleTable("invoice_line", "Позиции счёта", [
      ["invoice_line_id", "integer", "Первичный ключ", { primary_key: true }],
      ["invoice_id", "integer", "Счёт"],
      ["track_id", "integer", "Трек", { references: "track.track_id" }],
      ["unit_price", "numeric(10,2)", "Цена"],
      ["quantity", "integer", "Количество"],
    ], 2240),
  ],
  [
    { from: "track", to: "album", on: "track.album_id = album.album_id", kind: "many-to-one" },
    { from: "album", to: "artist", on: "album.artist_id = artist.artist_id", kind: "many-to-one" },
    { from: "invoice_line", to: "track", on: "invoice_line.track_id = track.track_id", kind: "many-to-one" },
  ],
);

export const ADVENTUREWORKS = stub(
  "adventureworks",
  "AdventureWorks",
  "PostgreSQL 16",
  "Крупная витрина производства и продаж: подходит для оконных функций и витрин.",
  ["sql-analytics"],
  [
    simpleTable("salesorderheader", "Шапка заказа", [
      ["salesorderid", "integer", "Первичный ключ", { primary_key: true }],
      ["orderdate", "date", "Дата заказа"],
      ["customerid", "integer", "Клиент"],
      ["territoryid", "integer", "Территория продаж"],
      ["totaldue", "numeric(19,4)", "Сумма к оплате"],
    ], 31465),
    simpleTable("salesorderdetail", "Позиции заказа", [
      ["salesorderdetailid", "integer", "Первичный ключ", { primary_key: true }],
      ["salesorderid", "integer", "Заказ", { references: "salesorderheader.salesorderid" }],
      ["productid", "integer", "Товар"],
      ["orderqty", "smallint", "Количество"],
      ["unitprice", "numeric(19,4)", "Цена"],
    ], 121317),
    simpleTable("product", "Товары", [
      ["productid", "integer", "Первичный ключ", { primary_key: true }],
      ["name", "text", "Название"],
      ["standardcost", "numeric(19,4)", "Себестоимость"],
    ], 504),
  ],
  [
    {
      from: "salesorderdetail",
      to: "salesorderheader",
      on: "salesorderdetail.salesorderid = salesorderheader.salesorderid",
      kind: "many-to-one",
    },
  ],
);

export const EMPLOYEES = stub(
  "employees",
  "Employees",
  "PostgreSQL 16",
  "База кадров с историей: зарплаты и должности хранятся интервалами дат.",
  ["sql-analytics"],
  [
    simpleTable("employees", "Сотрудники", [
      ["emp_no", "integer", "Табельный номер", { primary_key: true }],
      ["birth_date", "date", "Дата рождения"],
      ["first_name", "text", "Имя"],
      ["last_name", "text", "Фамилия"],
      ["hire_date", "date", "Дата найма"],
    ], 300024),
    simpleTable("salaries", "История зарплат интервалами", [
      ["emp_no", "integer", "Сотрудник", { references: "employees.emp_no" }],
      ["salary", "integer", "Оклад"],
      ["from_date", "date", "Начало интервала"],
      ["to_date", "date", "Конец интервала; 9999-01-01 — текущий"],
    ], 2844047),
    simpleTable("titles", "История должностей", [
      ["emp_no", "integer", "Сотрудник", { references: "employees.emp_no" }],
      ["title", "text", "Должность"],
      ["from_date", "date", "Начало"],
      ["to_date", "date", "Конец"],
    ], 443308),
  ],
  [
    { from: "salaries", to: "employees", on: "salaries.emp_no = employees.emp_no", kind: "many-to-one" },
    { from: "titles", to: "employees", on: "titles.emp_no = employees.emp_no", kind: "many-to-one" },
  ],
);
