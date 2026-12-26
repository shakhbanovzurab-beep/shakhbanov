import { describe, expect, it } from "vitest";

import type { DatasetSchema, TableSchema } from "../types";

import { completeSql, completeStatic, localNames, tablesInScope } from "./complete";

function table(name: string, columns: [string, string][]): TableSchema {
  return {
    name,
    schema: "public",
    note: "",
    approx_rows: 0,
    sample: [],
    columns: columns.map(([column, type]) => ({
      name: column,
      type,
      nullable: false,
      note: null,
      primary_key: column.endsWith("_id"),
      references: null,
    })),
  };
}

const CINEMA: DatasetSchema = {
  id: "dvdrental",
  title: "Кинопрокат",
  kind: "postgres",
  engine: "PostgreSQL 16",
  note: "",
  courses: [],
  relations: [],
  objects: [],
  caveats: [],
  tables: [
    table("actor", [
      ["actor_id", "integer"],
      ["first_name", "text"],
      ["last_name", "text"],
    ]),
    table("film", [
      ["film_id", "integer"],
      ["title", "text"],
      ["release_year", "integer"],
      ["rating", "text"],
    ]),
    table("rental", [
      ["rental_id", "integer"],
      ["rental_date", "date"],
      ["amount", "numeric(5,2)"],
    ]),
  ],
};

/** Подсказка в точке, отмеченной `|`. */
function at(code: string, schema: DatasetSchema | null = CINEMA) {
  const cursor = code.indexOf("|");
  return completeSql(code.replace("|", ""), cursor, schema);
}

function labels(code: string, schema: DatasetSchema | null = CINEMA): string[] {
  return (at(code, schema)?.items ?? []).map((item) => item.label);
}

describe("таблицы запроса", () => {
  it("находит таблицу без псевдонима", () => {
    expect(tablesInScope("SELECT * FROM film")).toEqual([{ table: "film", alias: "film" }]);
  });

  it("находит псевдоним", () => {
    expect(tablesInScope("SELECT * FROM film f")).toEqual([{ table: "film", alias: "f" }]);
  });

  it("понимает AS", () => {
    expect(tablesInScope("SELECT * FROM film AS f")).toEqual([{ table: "film", alias: "f" }]);
  });

  it("собирает соединения", () => {
    const scope = tablesInScope(
      "SELECT * FROM film f JOIN rental r ON r.film_id = f.film_id WHERE 1=1",
    );
    expect(scope).toEqual([
      { table: "film", alias: "f" },
      { table: "rental", alias: "r" },
    ]);
  });
});

describe("подсказка SQL", () => {
  it("предлагает колонку таблицы, уже названной во FROM", () => {
    // Случай из постановки: таблица указана, читатель вернулся в SELECT и
    // набрал «ac» — подсказка обязана знать про actor_id.
    expect(labels("SELECT ac| FROM actor")).toContain("actor_id");
  });

  it("не предлагает колонки чужих таблиц", () => {
    const found = labels("SELECT ti| FROM actor");
    expect(found).not.toContain("title");
  });

  it("после FROM предлагает таблицы, а не колонки", () => {
    const found = labels("SELECT * FROM fi|");
    expect(found).toContain("film");
    expect(found).not.toContain("first_name");
  });

  it("после JOIN тоже предлагает таблицы", () => {
    expect(labels("SELECT * FROM film JOIN re|")).toContain("rental");
  });

  it("после точки предлагает колонки владельца псевдонима", () => {
    const found = labels("SELECT f.ti| FROM film f JOIN actor a ON 1=1");
    // Совпадение с начала идёт первым, совпадение внутри слова — следом:
    // `rating` тоже содержит «ti», и прятать его было бы хуже.
    expect(found[0]).toBe("title");
    // Но колонок соседней таблицы здесь нет ни одной.
    expect(found).not.toContain("last_name");
  });

  it("после точки не путает псевдонимы", () => {
    const found = labels("SELECT a.la| FROM film f JOIN actor a ON 1=1");
    expect(found[0]).toBe("last_name");
    expect(found).not.toContain("title");
  });

  it("подсказывает и в WHERE", () => {
    expect(labels("SELECT * FROM film WHERE rat|")).toContain("rating");
  });

  it("подсказывает и в GROUP BY", () => {
    expect(labels("SELECT rating FROM film GROUP BY rat|")).toContain("rating");
  });

  it("показывает, какой таблице принадлежит колонка", () => {
    const suggestion = at("SELECT ti| FROM film f")?.items[0];
    expect(suggestion?.detail).toContain("f");
  });

  it("предлагает псевдонимы", () => {
    expect(labels("SELECT f| FROM film f")).toContain("f");
  });

  it("предлагает ключевые слова, когда таблиц ещё нет", () => {
    expect(labels("SEL|")).toContain("SELECT");
  });

  it("заменяет ровно набранное слово", () => {
    const found = at("SELECT ac| FROM actor");
    expect(found).not.toBeNull();
    expect(found?.from).toBe("SELECT ".length);
    expect(found?.to).toBe("SELECT ac".length);
  });

  it("без схемы предлагает хотя бы ключевые слова", () => {
    expect(labels("SEL|", null)).toContain("SELECT");
  });

  it("без схемы не выдумывает колонок", () => {
    expect(labels("SELECT ac| FROM actor", null)).not.toContain("actor_id");
  });

  it("молчит, когда предложить нечего", () => {
    expect(at("SELECT zzzqqq| FROM actor")).toBeNull();
  });
});

describe("запасная подсказка Python", () => {
  it("предлагает встроенные имена", () => {
    const found = completeStatic("pri", 3, "python");
    expect(found?.items.map((item) => item.label)).toContain("print");
  });

  it("не срабатывает на одной букве: список мешал бы набирать", () => {
    expect(completeStatic("p", 1, "python")).toBeNull();
  });

  it("после точки молчит: что за объект слева, знает только ядро", () => {
    expect(completeStatic("df.gr", 5, "python")).toBeNull();
  });

  it("для PySpark добавляет свои имена", () => {
    const found = completeStatic("group", 5, "pyspark");
    expect(found?.items.map((item) => item.label)).toContain("groupBy");
  });

  it("предлагает переменную, объявленную выше", () => {
    const code = "ratings = load()\nrat";
    const found = completeStatic(code, code.length, "python");
    expect(found?.items.map((item) => item.label)).toContain("ratings");
  });

  it("имена читателя идут раньше встроенных", () => {
    const code = "sorted_films = 1\nsor";
    const found = completeStatic(code, code.length, "python");
    expect(found?.items[0]?.label).toBe("sorted_films");
  });

  it("видит функции, классы и псевдонимы импорта", () => {
    const code = "import pandas as pd\nclass Bag: pass\ndef pack(): pass\np";
    const names = localNames(code).map((item) => item.label);
    expect(names).toEqual(expect.arrayContaining(["pd", "pandas", "Bag", "pack"]));
  });

  it("видит переменную цикла — ради неё подсказка и нужна", () => {
    const code = "for film_title in films:\n    print(film_t";
    const found = completeStatic(code, code.length, "python");
    expect(found?.items.map((item) => item.label)).toContain("film_title");
  });

  it("не принимает ключевое слово за имя", () => {
    expect(localNames("for in items:").map((item) => item.label)).not.toContain("in");
  });

  it("не предлагает само набранное слово", () => {
    const code = "counter = 0\ncounter";
    expect(completeStatic(code, code.length, "python")).toBeNull();
  });

  it("берёт имена из ячеек выше", () => {
    const found = completeStatic("fra", 3, "python", "frame = read_csv('a.csv')");
    expect(found?.items.map((item) => item.label)).toContain("frame");
  });
});
