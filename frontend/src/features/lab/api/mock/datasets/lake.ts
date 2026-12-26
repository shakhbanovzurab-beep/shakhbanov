/** Объектное хранилище для PySpark: учебное озеро данных. */

import type { DatasetSchema, StorageObject } from "../../../types";
import { columns } from "./schema-builders";

const LAKE_OBJECTS: StorageObject[] = [
  {
    path: "s3a://lab-datasets/taxi/trips/",
    format: "parquet",
    size_bytes: 1_820_000_000,
    note: "Поездки такси: одна строка — поездка. Разбит по месяцам.",
    partitioned_by: ["pickup_month"],
    columns: columns([
      ["trip_id", "long", "Идентификатор поездки"],
      ["pickup_at", "timestamp", "Время начала"],
      ["dropoff_at", "timestamp", "Время конца"],
      ["passenger_count", "int", "Пассажиров", { nullable: true }],
      ["trip_distance", "double", "Расстояние, мили"],
      ["fare_amount", "double", "Стоимость поездки"],
      ["payment_type", "string", "Способ оплаты"],
      ["pickup_month", "string", "Партиция: YYYY-MM"],
    ]),
  },
  {
    path: "s3a://lab-datasets/retail/events/",
    format: "parquet",
    size_bytes: 640_000_000,
    note: "События интернет-магазина: просмотры, корзины, покупки.",
    partitioned_by: ["event_date"],
    columns: columns([
      ["user_id", "long", "Пользователь"],
      ["session_id", "string", "Сессия"],
      ["event_type", "string", "view, cart, purchase"],
      ["product_id", "long", "Товар"],
      ["price", "double", "Цена в момент события"],
      ["event_ts", "timestamp", "Время события"],
      ["event_date", "date", "Партиция"],
    ]),
  },
  {
    path: "s3a://lab-datasets/logs/nginx/",
    format: "json",
    size_bytes: 96_000_000,
    note: "Сырые логи веб-сервера: пример разбора полуструктурированных данных.",
    partitioned_by: ["dt"],
    columns: columns([
      ["ts", "string", "Время запроса"],
      ["path", "string", "Путь"],
      ["status", "int", "Код ответа"],
      ["bytes", "long", "Размер ответа"],
      ["user_agent", "string", "Клиент", { nullable: true }],
      ["dt", "string", "Партиция"],
    ]),
  },
];

export const LAKE: DatasetSchema = {
  id: "lab-lake",
  title: "Учебное озеро данных",
  kind: "s3",
  engine: "PySpark 3.5 · S3",
  note: "Бакет с учебными файлами: такси, события магазина и логи.",
  courses: ["pyspark"],
  tables: [],
  relations: [],
  objects: LAKE_OBJECTS,
  caveats: [
    "Пути указывают на будущий бакет: пока чтение подменяется данными в браузере.",
    "Партиции обязательны в фильтре — иначе учебный кластер читает весь набор.",
  ],
};
