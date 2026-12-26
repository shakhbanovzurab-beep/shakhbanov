"use client";

import { useCallback } from "react";

import { completeSql, completeStatic, type Completion } from "../lib/complete";
import type { LabLanguage } from "../types";

import { useDatasetSchema } from "./useDatasetSchema";

/**
 * Подсказка редактора, собранная под конкретный блок.
 *
 * Что предлагать — зависит от языка и от того, с чем работает блок: SQL берёт
 * таблицы из схемы набора, Python и PySpark — имена из самого кода. Редактор
 * об этом не знает и знать не должен: он показывает список и вставляет
 * выбранное.
 *
 * Схема запрашивается только для SQL. Тянуть каталог базы в блок с Python
 * незачем: имена таблиц там не подсказываются.
 *
 * `scope` — код, выполненный до этого места: в ноутбуке это ячейки выше.
 * Ядро одно на весь ноутбук, и переменная из первой ячейки жива в пятой.
 */
export function useCompletion(
  language: LabLanguage,
  datasetId?: string,
): (code: string, cursor: number, scope?: string) => Completion | null {
  const schema = useDatasetSchema(language === "sql" ? datasetId : undefined);

  return useCallback(
    (code: string, cursor: number, scope = "") =>
      language === "sql"
        ? completeSql(code, cursor, schema)
        : completeStatic(code, cursor, language, scope),
    [language, schema],
  );
}
