import { describe, expect, it } from "vitest";

import {
  CUT_REFERENCE,
  CUT_SPAN,
  CUT_TAKES,
  FINAL_FROM,
  FINAL_SPAN,
  FINAL_TO,
  KEYS_END,
  KEYS_NUDGE,
  KEYS_SPAN,
  KEYS_START,
  SPEED_DEFAULT,
  SPEED_LIMIT,
  SPEED_SPAN,
  TAKE_DEFAULT,
  TAKE_SPAN,
  TAKE_STARTS,
  VIEWS_SPAN,
  VIEWS_TARGETS,
} from "./studio-scenes";
import { codirected, norm, opposite, type Pt, same, sameLength, shift, sub } from "./vectors";

/**
 * Проверка сцен.
 *
 * Здесь ловятся две породы дефектов, которые иначе замечает только читатель.
 * Первая — ловушка, переставшая быть ловушкой: если карточка «та же длина,
 * другое направление» после правки чисел окажется просто равной опорной,
 * задание молча потеряет смысл. Вторая — стрелка, вылезшая за край холста:
 * на картинке она обрежется, и виноватым будет выглядеть читатель.
 */

const fits = (p: Pt, span: number): boolean => Math.abs(p.x) <= span && Math.abs(p.y) <= span;

const take = (id: string) => {
  const found = CUT_TAKES.find((c) => c.id === id);
  if (found === undefined) throw new Error(`нет карточки ${id}`);
  return found;
};

describe("монтажный лист", () => {
  it("равных опорному ровно два, и они отложены из разных мест", () => {
    const equal = CUT_TAKES.filter((c) => same(c.move, CUT_REFERENCE));
    expect(equal).toHaveLength(2);
    expect(same(equal[0]!.from, equal[1]!.from)).toBe(false);
  });

  it("каждая подмена ломает ровно то, что должна", () => {
    // Развёрнутая: длина сохранена, направление встречное.
    expect(sameLength(take("reversed").move, CUT_REFERENCE)).toBe(true);
    expect(opposite(take("reversed").move, CUT_REFERENCE)).toBe(true);

    // Переставленные координаты: длина сохранена, направление другое.
    expect(sameLength(take("swapped").move, CUT_REFERENCE)).toBe(true);
    expect(codirected(take("swapped").move, CUT_REFERENCE)).toBe(false);
    expect(opposite(take("swapped").move, CUT_REFERENCE)).toBe(false);

    // Укороченная: направление то же, длина меньше.
    expect(codirected(take("half").move, CUT_REFERENCE)).toBe(true);
    expect(sameLength(take("half").move, CUT_REFERENCE)).toBe(false);
    expect(norm(take("half").move)).toBeLessThan(norm(CUT_REFERENCE));

    // Почти совпавшая: одна координата сходится, другая нет.
    const almost = take("almost").move;
    expect(almost.x === CUT_REFERENCE.x).not.toBe(almost.y === CUT_REFERENCE.y);
    expect(same(almost, CUT_REFERENCE)).toBe(false);
  });

  it("ни одна стрелка не вылезает за карточку", () => {
    for (const card of CUT_TAKES) {
      expect(fits(card.from, CUT_SPAN)).toBe(true);
      expect(fits(shift(card.from, card.move), CUT_SPAN)).toBe(true);
    }
  });

  it("у каждой карточки свой разбор на двух языках", () => {
    const ids = CUT_TAKES.map((c) => c.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const card of CUT_TAKES) {
      expect(card.why.ru.trim()).not.toBe("");
      expect(card.why.en.trim()).not.toBe("");
    }
  });
});

describe("дубль", () => {
  it("самолётики стоят врозь и все помещаются на лист", () => {
    expect(TAKE_STARTS.length).toBeGreaterThanOrEqual(3);
    const seen = new Set(TAKE_STARTS.map((p) => `${p.x}:${p.y}`));
    expect(seen.size).toBe(TAKE_STARTS.length);
    for (const start of TAKE_STARTS) expect(fits(start, TAKE_SPAN)).toBe(true);
  });

  it("команда по умолчанию не выносит ни одну стрелку за край", () => {
    for (const start of TAKE_STARTS) {
      expect(fits(shift(start, TAKE_DEFAULT), TAKE_SPAN)).toBe(true);
    }
  });
});

describe("ключевые кадры", () => {
  it("обе точки и общий сдвиг помещаются в кадр", () => {
    expect(fits(KEYS_START, KEYS_SPAN)).toBe(true);
    expect(fits(KEYS_END, KEYS_SPAN)).toBe(true);
    expect(fits(shift(KEYS_START, KEYS_NUDGE), KEYS_SPAN)).toBe(true);
    expect(fits(shift(KEYS_END, KEYS_NUDGE), KEYS_SPAN)).toBe(true);
  });

  it("сдвиг обоих кадров не меняет смещения — ради этого кнопка и стоит", () => {
    const before = sub(KEYS_END, KEYS_START);
    const after = sub(shift(KEYS_END, KEYS_NUDGE), shift(KEYS_START, KEYS_NUDGE));
    expect(after).toEqual(before);
  });

  it("кадры различаются: иначе смещение было бы нулевым с самого начала", () => {
    expect(same(KEYS_START, KEYS_END)).toBe(false);
  });
});

describe("скорость", () => {
  it("стартовое смещение укладывается в предел, чтобы читатель сначала увидел норму", () => {
    expect(fits(SPEED_DEFAULT, SPEED_SPAN)).toBe(true);
    expect(norm(SPEED_DEFAULT)).toBeLessThanOrEqual(SPEED_LIMIT);
  });

  it("предел достижим на этом поле: иначе рябь нельзя было бы показать", () => {
    expect(norm({ x: SPEED_SPAN, y: SPEED_SPAN })).toBeGreaterThan(SPEED_LIMIT);
  });
});

describe("три вида", () => {
  it("все цели помещаются в поле и различаются", () => {
    const seen = new Set(VIEWS_TARGETS.map((t) => `${t.at.x}:${t.at.y}:${t.at.z}`));
    expect(seen.size).toBe(VIEWS_TARGETS.length);
    for (const target of VIEWS_TARGETS) {
      for (const c of [target.at.x, target.at.y, target.at.z]) expect(Math.abs(c)).toBeLessThanOrEqual(VIEWS_SPAN);
    }
  });

  it("первая цель занимает все три оси, последняя лежит на одной", () => {
    const first = VIEWS_TARGETS[0]!.at;
    expect([first.x, first.y, first.z].every((c) => c !== 0)).toBe(true);

    const last = VIEWS_TARGETS[VIEWS_TARGETS.length - 1]!.at;
    expect([last.x, last.y, last.z].filter((c) => c === 0)).toHaveLength(2);
  });

  it("ни одна цель не нулевая: собирать было бы нечего", () => {
    for (const target of VIEWS_TARGETS) {
      expect(norm({ x: target.at.x, y: target.at.y }) + Math.abs(target.at.z)).toBeGreaterThan(0);
    }
  });
});

describe("сдача", () => {
  it("оба кадра помещаются на лист и не совпадают", () => {
    expect(fits(FINAL_FROM, FINAL_SPAN)).toBe(true);
    expect(fits(FINAL_TO, FINAL_SPAN)).toBe(true);
    expect(same(FINAL_FROM, FINAL_TO)).toBe(false);
  });
});
