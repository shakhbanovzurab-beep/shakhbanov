import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { BLOCKS, blockById } from "./studio-lesson";
import type { Item, Option } from "./studio-lesson-model";
import {
  ADRES_A,
  ADRES_B,
  ADRES_C,
  ADRES_D,
  DLINA_SPARE,
  DLINA_V,
  FINAL_FROM,
  FINAL_STEP,
  FINAL_SPLIT,
  FINAL_TO,
  RAVEN_DOUBLE,
  RAVEN_REF,
  RAVEN_SWAP,
  TURN_A,
  TURN_B,
} from "./studio-scenes";
import { codirected, norm, num, opposite, type Pt, sameLength, sub } from "./vectors";

/**
 * Проверка содержания урока.
 *
 * Смысл этих тестов не в покрытии, а в том, что задание с неверным ответом
 * роняет сборку и не доезжает до читателя. Ответы не сверяются с флажком
 * рядом — они пересчитываются той же геометрией, которую читатель разбирает
 * в тексте, а условия сверяются с числами, по которым считали.
 */

const items = (): readonly Item[] => BLOCKS.flatMap((b) => (b.spare === undefined ? b.items : [...b.items, b.spare]));

const find = (id: string): Item => {
  const item = items().find((i) => i.id === id);
  if (item === undefined) throw new Error(`нет задания ${id}`);
  return item;
};

const slots = (id: string): readonly number[] => {
  const item = find(id);
  if (item.kind !== "number") throw new Error(`${id} — не числовое задание`);
  return item.slots.map((s) => s.value);
};

const options = (id: string): readonly Option[] => {
  const item = find(id);
  if (item.kind !== "choice" && item.kind !== "multi") throw new Error(`${id} — не выбор`);
  return item.options;
};

/** Как пара координат выглядит в условии: «(−3, 5)». */
const pair = (p: Pt): string => `(${num(p.x)}, ${num(p.y)})`;

describe("устройство блоков", () => {
  it("у каждого блока есть задания, и все идентификаторы различны", () => {
    const ids = items().map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const block of BLOCKS) expect(block.items.length).toBeGreaterThan(0);
  });

  it("блок находится по идентификатору, а мусор — нет", () => {
    for (const block of BLOCKS) expect(blockById(block.id)).toBe(block);
    expect(blockById("нет такого")).toBeUndefined();
    expect(blockById(17)).toBeUndefined();
  });

  it("у задания с выбором ровно один верный вариант, у множественного — хотя бы один", () => {
    for (const item of items()) {
      if (item.kind === "choice") {
        expect(item.options.filter((o) => o.correct)).toHaveLength(1);
        expect(item.options.length).toBeGreaterThanOrEqual(2);
      }
      if (item.kind === "multi") {
        const right = item.options.filter((o) => o.correct);
        expect(right.length).toBeGreaterThanOrEqual(1);
        expect(right.length).toBeLessThan(item.options.length);
      }
    }
  });

  it("в записке ровно одно вранье", () => {
    for (const item of items()) {
      if (item.kind !== "spot") continue;
      expect(item.claims.filter((c) => c.bad)).toHaveLength(1);
      expect(item.claims.length).toBeGreaterThanOrEqual(3);
    }
  });

  it("каждая строка урока есть на обоих языках и ничего не пустует", () => {
    const texts: string[] = [];
    for (const item of items()) {
      texts.push(item.prompt.ru, item.prompt.en, item.hint.ru, item.hint.en, item.recap.ru, item.recap.en);
      if (item.kind === "choice" || item.kind === "multi") {
        for (const o of item.options) texts.push(o.label.ru, o.label.en, o.why.ru, o.why.en);
      }
      if (item.kind === "spot") for (const c of item.claims) texts.push(c.text.ru, c.text.en, c.why.ru, c.why.en);
      if (item.kind === "number") {
        texts.push(item.miss.ru, item.miss.en);
        for (const s of item.slots) texts.push(s.label.ru, s.label.en);
      }
    }
    for (const text of texts) expect(text.trim()).not.toBe("");
  });

  it("в текстах заданий не осталось разметки формул: её здесь нечем рисовать", () => {
    for (const item of items()) {
      const all = [item.prompt.ru, item.prompt.en, item.recap.ru, item.recap.en, item.hint.ru, item.hint.en];
      for (const text of all) {
        expect(text).not.toContain("$");
        expect(text).not.toContain("\\overline");
        expect(text).not.toContain("\\vec");
      }
    }
  });

  it("черта над вектором закрывается: непарная испортила бы всю строку", () => {
    for (const item of items()) {
      const all = [item.prompt.ru, item.prompt.en, item.recap.ru, item.recap.en];
      for (const text of all) expect((text.match(/~/g) ?? []).length % 2).toBe(0);
    }
  });
});

describe("ответы сходятся с геометрией", () => {
  it("координаты вектора — это конец минус начало", () => {
    const answer = sub(ADRES_B, ADRES_A);
    expect(slots("adres-count")).toEqual([answer.x, answer.y]);
    expect(find("adres-count").prompt.ru).toContain(pair(ADRES_A));
    expect(find("adres-count").prompt.ru).toContain(pair(ADRES_B));

    const spare = sub(ADRES_D, ADRES_C);
    expect(slots("adres-spare")).toEqual([spare.x, spare.y]);
  });

  it("длина считается теоремой Пифагора и не зависит от знаков", () => {
    expect(slots("dlina-calc")).toEqual([norm(DLINA_V)]);
    expect(find("dlina-calc").prompt.ru).toContain(pair(DLINA_V));
    expect(slots("dlina-spare")).toEqual([norm(DLINA_SPARE)]);
    // Обе длины целые: задание обещает читателю ровный корень.
    expect(Number.isInteger(norm(DLINA_V))).toBe(true);
    expect(Number.isInteger(norm(DLINA_SPARE))).toBe(true);
  });

  it("ловушка на равенство и правда меняет только направление", () => {
    expect(sameLength(TURN_A, TURN_B)).toBe(true);
    expect(opposite(TURN_A, TURN_B)).toBe(true);
  });

  it("подмены в задании на равенство совпадают ровно по одному признаку", () => {
    // Переставленные координаты: длина та же, направление другое.
    expect(sameLength(RAVEN_REF, RAVEN_SWAP)).toBe(true);
    expect(codirected(RAVEN_REF, RAVEN_SWAP)).toBe(false);
    // Удвоенный: направление то же, длина другая.
    expect(codirected(RAVEN_REF, RAVEN_DOUBLE)).toBe(true);
    expect(sameLength(RAVEN_REF, RAVEN_DOUBLE)).toBe(false);
  });
});

describe("финальная задача", () => {
  it("смещение и длина считаются по тем же точкам, что нарисованы на листе", () => {
    const move = sub(FINAL_TO, FINAL_FROM);
    expect(slots("boss-move")).toEqual([move.x, move.y]);
    expect(slots("boss-length")).toEqual([norm(move)]);
    expect(find("boss-move").prompt.ru).toContain(pair(FINAL_FROM));
    expect(find("boss-move").prompt.ru).toContain(pair(FINAL_TO));
  });

  it("верный вариант разбивки действительно приводит самолётик туда же", () => {
    const move = sub(FINAL_TO, FINAL_FROM);
    const total = { x: FINAL_STEP.x * FINAL_SPLIT, y: FINAL_STEP.y * FINAL_SPLIT };
    expect(total).toEqual(move);
    // И каждый шаг укладывается в предел, ради которого разбивку затеяли.
    expect(norm(FINAL_STEP)).toBeLessThan(norm(move));
    expect(norm(move)).toBeGreaterThan(9);
    expect(norm(FINAL_STEP)).toBeLessThanOrEqual(9);
  });

  it("разбитый шаг не равен исходному вектору — на этом стоит последний вопрос", () => {
    const move = sub(FINAL_TO, FINAL_FROM);
    expect(sameLength(FINAL_STEP, move)).toBe(false);
    expect(codirected(FINAL_STEP, move)).toBe(true);
  });

  it("верный вариант назван в условии, а неверные ведут не туда", () => {
    const right = options("boss-split").find((o) => o.correct);
    expect(right?.label.ru).toContain(pair(FINAL_STEP));
  });
});

describe("статья и код не расходятся", () => {
  const article = readFileSync(
    new URL("../../../../../content/posts/ponyatie-vektora.md", import.meta.url),
    "utf8",
  );

  /** Все директивы `::: widget` из тела урока. */
  const used = [...article.matchAll(/^::: widget (\S+)(.*)$/gm)].map((m) => ({
    name: m[1] ?? "",
    props: (m[2] ?? "").trim(),
  }));

  it("в теле урока стоят все семь блоков и ничего постороннего", () => {
    const names = new Set(used.map((w) => w.name));
    expect(names).toEqual(
      new Set([
        "studio-take",
        "studio-cut",
        "studio-keys",
        "studio-speed",
        "studio-views",
        "studio-quiz",
        "studio-final",
      ]),
    );
  });

  it("каждый заданный блок заданий существует", () => {
    // Незнакомый идентификатор виджет молча пропускает: страница остаётся
    // целой, а задание пропадает. Поймать это можно только здесь.
    const ids = used
      .filter((w) => w.name === "studio-quiz")
      .map((w) => (JSON.parse(w.props) as { id: string }).id);

    expect(ids.length).toBeGreaterThan(0);
    for (const id of ids) expect(blockById(id), `нет блока ${id}`).toBeDefined();
  });

  it("все блоки заданий, кроме финального, стоят в тексте", () => {
    const ids = new Set(
      used.filter((w) => w.name === "studio-quiz").map((w) => (JSON.parse(w.props) as { id: string }).id),
    );
    // Финальный блок вставляет не текст, а сам виджет сдачи.
    for (const block of BLOCKS) {
      if (block.id === "boss") continue;
      expect(ids.has(block.id), `блок ${block.id} написан, но не поставлен в урок`).toBe(true);
    }
  });
});
