/** Сборка схемы набора из коротких записей: колонки, таблица, набор без данных. */

import type { ColumnSchema, DatasetSchema, RelationSchema, TableSchema } from "../../../types";

/** Короткая запись колонки: `имя тип флаги`. Разворачивается в `ColumnSchema`. */
export type ColumnSpec = [name: string, type: string, note: string, extra?: Partial<ColumnSchema>];

export function columns(specs: ColumnSpec[]): ColumnSchema[] {
  return specs.map(([name, type, note, extra]) => ({
    name,
    type,
    nullable: extra?.nullable ?? false,
    note: note === "" ? null : note,
    primary_key: false,
    references: null,
    ...extra,
  }));
}

export function stub(
  id: string,
  title: string,
  engine: string,
  note: string,
  courses: string[],
  tables: TableSchema[],
  relations: RelationSchema[],
): DatasetSchema {
  return {
    id,
    title,
    kind: "postgres",
    engine,
    note,
    courses,
    tables,
    relations,
    objects: [],
    caveats: ["Набор подключается вместе с учебным PostgreSQL: пока доступна только схема."],
  };
}

export function simpleTable(name: string, note: string, specs: ColumnSpec[], approxRows: number): TableSchema {
  return { name, schema: "public", note, columns: columns(specs), approx_rows: approxRows, sample: [] };
}
