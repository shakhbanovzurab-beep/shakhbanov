import { describe, expect, it } from "vitest";

import { runPySpark } from "./engine";

/**
 * Учебный PySpark: характеризационный набор перед разрезом.
 *
 * Корпус цепочек покрывает чтение из учебного озера, фильтры через `col` и
 * строкой, выборку колонок, группировку с агрегатами, сортировку, предел,
 * перенос строк цепочки, терминальные действия — и ошибки: не указан
 * источник, нет данных по пути, неизвестная колонка.
 */

const READ = 'from pyspark.sql import functions as F\ntrips = spark.read.parquet("s3a://lab-datasets/taxi/trips/")\n';

const CORPUS = [
  READ + "trips.show(3)",
  READ + "trips.count()",
  READ + "trips.printSchema()",
  READ + 'trips.filter(F.col("fare_amount") > 30).select("trip_id", "fare_amount", "payment_type").orderBy(F.col("fare_amount").desc()).limit(5).show()',
  READ + 'trips.where("trip_distance < 1").select("trip_id", "trip_distance").sort("trip_distance").show(4)',
  READ +
    '(trips\n    .filter(F.col("passenger_count") >= 2)\n    .groupBy("payment_type")\n    .agg(F.avg("fare_amount").alias("avg_fare"), F.count("trip_id").alias("trips"))\n    .orderBy("payment_type")\n    .show())',
  READ + 'trips.groupBy("pickup_month").agg(F.sum("fare_amount"), F.min("trip_distance"), F.max("trip_distance")).orderBy("pickup_month").show()',
  READ + 'trips.select("payment_type").distinct().orderBy("payment_type").show()',
  READ + 'trips.cache()\ntrips.repartition(4).coalesce(1).persist().groupby("payment_type").count().orderBy("payment_type").show()',
  READ + 'trips.orderBy(F.col("trip_distance").desc()).first()',
  READ + 'trips.select("trip_id").take(2)',
  READ + 'trips.select("trip_id").limit(2).collect()',
  'events = spark.read.format("parquet").load("s3a://lab-datasets/retail/events")\nevents.groupBy("event_type").count().orderBy("event_type").show()',
  'logs = spark.read.json("s3a://lab-datasets/logs/nginx")\nlogs.filter(F.col("status") == 500).groupBy("path").count().orderBy(F.col("count").desc(), "path").show()',
  "trips.show()",
  'spark.read.parquet("s3a://lab-datasets/missing").show()',
  READ + 'trips.select("no_such_column").show()',
];

describe("учебный PySpark", () => {
  it("считает корпус цепочек так же, как прежде", () => {
    const answers = CORPUS.map((code) => {
      try {
        return { code, outputs: runPySpark(code) };
      } catch (error) {
        const failure = error as Error & { ename?: string };
        return { code, error: failure.ename ?? failure.name, message: failure.message };
      }
    });
    expect(answers).toMatchSnapshot();
  });
});
