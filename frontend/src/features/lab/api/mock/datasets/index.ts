/**
 * Реестр учебных датасетов — прообраз будущего knowledge layer.
 *
 * Одна и та же запись обслуживает три вещи: список баз в интерфейсе, обзор
 * схемы рядом с редактором и контекст, который уходит Leo. Поэтому в схеме
 * есть не только типы колонок, но и назначение таблиц, связи и оговорки:
 * без них агент собирает JOIN наугад, а читатель не понимает, что внутри.
 *
 * Данными пока наполнен только кинопрокат (он же Pagila) — на нём работают
 * задания. У остальных наборов описана схема: список и обзор данных должны
 * выглядеть и вести себя одинаково ещё до того, как появятся контейнеры с
 * этими базами.
 */

import type { DatasetSchema } from "../../../types";
import type { MemoryDatabase } from "../sql/memory";
import { CLICKSTREAM, ONLINE_RETAIL, ONLINE_RETAIL_II, ONLINE_SHOPPERS } from "./analytics";
import { CINEMA, PAGILA } from "./cinema";
import { CINEMA_TABLE_NAMES, CINEMA_TABLES } from "./cinema-data";
import { ADVENTUREWORKS, CHINOOK, EMPLOYEES, NORTHWIND } from "./classic-databases";
import { LAKE } from "./lake";

export const DATASETS: DatasetSchema[] = [
  CINEMA,
  PAGILA,
  NORTHWIND,
  ADVENTUREWORKS,
  CHINOOK,
  EMPLOYEES,
  ONLINE_RETAIL,
  ONLINE_RETAIL_II,
  CLICKSTREAM,
  ONLINE_SHOPPERS,
  LAKE,
];

/** Наборы, по которым мок умеет по-настоящему исполнять SQL. */
const RUNNABLE = new Set(["dvdrental", "pagila"]);

/** Таблицы в памяти собираются один раз: они неизменяемы и общие для всех. */
const CINEMA_DB: MemoryDatabase = new Map(
  CINEMA_TABLE_NAMES.map((name, index) => [name, CINEMA_TABLES[index]]),
);

export function getDatabase(datasetId: string | undefined): MemoryDatabase | null {
  return datasetId !== undefined && RUNNABLE.has(datasetId) ? CINEMA_DB : null;
}

export function findDataset(datasetId: string): DatasetSchema | null {
  return DATASETS.find((dataset) => dataset.id === datasetId) ?? null;
}
