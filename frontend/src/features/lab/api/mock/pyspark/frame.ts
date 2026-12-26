/** Кадр данных учебного Spark, его вывод и ошибка. */

import type { CellValue, TableColumn } from "../../../types";
import type { LakeRow } from "../datasets/lake-data";

export class SparkError extends Error {
  constructor(
    readonly ename: string,
    message: string,
  ) {
    super(message);
    this.name = ename;
  }
}

export type SparkFrame = { columns: string[]; rows: LakeRow[]; source: string };

export type SparkOutput =
  | { kind: "log"; text: string }
  | { kind: "table"; columns: TableColumn[]; rows: CellValue[][]; note: string };
