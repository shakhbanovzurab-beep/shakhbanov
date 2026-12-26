"use client";

import type { Locale } from "@/shared/api/types";

import { JupyterWorkspace } from "../notebook/JupyterWorkspace";

import { LabConsole } from "./LabConsole";

/**
 * Готовые среды по языкам.
 *
 * Отдельные компоненты, а не один с параметром «язык»: у каждой среды свои
 * умолчания — база, заготовка кода, подпись, — и подставлять их снаружи
 * каждый раз значило бы держать эти знания в вызывающем коде. Внутри все три
 * собираются из одного `LabConsole`, поэтому расходятся только тем, чем и
 * должны.
 */

type WorkspaceProps = {
  locale: Locale;
  /** Код в редакторе при открытии. Обычно — пример из статьи. */
  initialCode?: string;
  datasetId?: string;
  title?: string;
};

const SQL_STARTER = `SELECT
    f.title,
    f.release_year,
    f.rating
FROM film f
ORDER BY f.release_year, f.title
LIMIT 10`;

const PYTHON_STARTER = `values = [12, 7, 3, 21, 8]

print("сумма:", sum(values))
print("среднее:", round(sum(values) / len(values), 2))`;

const PYSPARK_STARTER = `from pyspark.sql import functions as F

trips = spark.read.parquet("s3a://lab-datasets/taxi/trips/")
trips.printSchema()
trips.show(5)`;

export function SqlWorkspace({ locale, initialCode, datasetId, title }: WorkspaceProps) {
  return (
    <LabConsole
      language="sql"
      locale={locale}
      initialCode={initialCode ?? SQL_STARTER}
      datasetId={datasetId ?? "dvdrental"}
      title={title ?? "SQL"}
      course="sql-basics"
    />
  );
}

export function PythonWorkspace({ locale, initialCode, title }: WorkspaceProps) {
  return (
    <LabConsole
      language="python"
      locale={locale}
      initialCode={initialCode ?? PYTHON_STARTER}
      title={title ?? "Python"}
      course="python-basics"
    />
  );
}

export function PySparkWorkspace({ locale, initialCode, datasetId, title }: WorkspaceProps) {
  return (
    <LabConsole
      language="pyspark"
      locale={locale}
      initialCode={initialCode ?? PYSPARK_STARTER}
      datasetId={datasetId ?? "lab-lake"}
      title={title ?? "PySpark"}
      course="pyspark"
    />
  );
}

/**
 * Ноутбук PySpark: несколько ячеек поверх того же озера.
 *
 * Вынесен отдельно, потому что в курсе про Spark разбор почти всегда идёт
 * ячейками — чтение, схема, агрегация, — а не одним запуском.
 */
export function PySparkNotebook({ locale, title }: WorkspaceProps) {
  return (
    <JupyterWorkspace
      language="pyspark"
      locale={locale}
      datasetId="lab-lake"
      title={title ?? "PySpark · ноутбук"}
      course="pyspark"
      initialCells={[
        { kind: "text", source: "Читаем поездки такси и смотрим схему." },
        {
          kind: "code",
          source:
            'from pyspark.sql import functions as F\n\ntrips = spark.read.parquet("s3a://lab-datasets/taxi/trips/")\ntrips.printSchema()',
        },
        {
          kind: "code",
          source:
            'trips.filter("trip_distance > 5").groupBy("payment_type").agg(F.avg("fare_amount").alias("avg_fare")).show()',
        },
      ]}
    />
  );
}
