"use client";

import { useEffect, useState } from "react";

import { useLabApi } from "../api/LabApiProvider";
import type { DatasetSchema } from "../types";

/**
 * Схема набора данных: состав таблиц и колонок.
 *
 * Нужна двоим — обзору данных и подсказке в редакторе, — и берётся один раз
 * на набор. Ответ кладётся в общий на модуль кэш: обзор и редактор стоят
 * рядом в одном блоке, и два одинаковых запроса при открытии страницы были
 * бы ровно тем, чего кэш и существует избегать.
 *
 * Загруженное хранится вместе с именем набора, а не отдельно от него: при
 * переключении набора старая схема перестаёт подходить сразу, а не после
 * того, как эффект успеет её сбросить. Читатель, сменивший набор, ни одного
 * кадра не видит чужие таблицы в подсказках.
 *
 * Схема не меняется в течение сессии: её отдаёт бэкенд, читая каталог базы,
 * и обновляется она только вместе с самим набором данных.
 */

const cache = new Map<string, Promise<DatasetSchema>>();

type Loaded = { id: string; schema: DatasetSchema };

export function useDatasetSchema(datasetId: string | undefined): DatasetSchema | null {
  const api = useLabApi();
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    if (datasetId === undefined) return undefined;

    let alive = true;
    let pending = cache.get(datasetId);
    if (pending === undefined) {
      pending = api.getDatasetSchema(datasetId);
      cache.set(datasetId, pending);
      // Неудачный запрос из кэша убирается: иначе одна сетевая ошибка
      // оставила бы набор без схемы до перезагрузки страницы.
      pending.catch(() => cache.delete(datasetId));
    }
    pending.then(
      (schema) => {
        if (alive) setLoaded({ id: datasetId, schema });
      },
      () => {
        // Без схемы редактор работает, просто без подсказок по таблицам.
      },
    );

    return () => {
      alive = false;
    };
  }, [api, datasetId]);

  return loaded !== null && loaded.id === datasetId ? loaded.schema : null;
}
