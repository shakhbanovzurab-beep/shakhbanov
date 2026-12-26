import { describe, expect, it } from "vitest";

import {
  codirected,
  fromScreen,
  head,
  lengthIsExact,
  lengthLabel,
  plural,
  norm,
  opposite,
  project,
  row,
  sameLength,
  shaft,
  snap,
  sub,
  sx,
  sy,
  VIEW,
} from "./vectors";

describe("координаты сетки", () => {
  it("переводит клетку на холст и обратно без потерь", () => {
    const span = 9;
    for (const p of [
      { x: 0, y: 0 },
      { x: -9, y: 9 },
      { x: 4, y: -7 },
    ]) {
      const back = fromScreen(span, sx(span, p.x), sy(span, p.y));
      expect(back.x).toBeCloseTo(p.x, 9);
      expect(back.y).toBeCloseTo(p.y, 9);
    }
  });

  it("держит начало координат в центре холста", () => {
    expect(sx(8, 0)).toBeCloseTo(VIEW / 2, 9);
    expect(sy(8, 0)).toBeCloseTo(VIEW / 2, 9);
  });

  it("ось Oy растёт вверх, то есть вниз по холсту", () => {
    expect(sy(8, 3)).toBeLessThan(sy(8, -3));
  });

  it("не выпускает перетаскиваемую точку за край сетки", () => {
    expect(snap(6, { x: 41.2, y: -99 })).toEqual({ x: 6, y: -6 });
    expect(snap(6, { x: -2.4, y: 3.5 })).toEqual({ x: -2, y: 4 });
  });
});

describe("сравнение векторов", () => {
  const ref = { x: 6, y: -8 };

  it("равенство не зависит от точки, из которой отложен вектор", () => {
    expect(sub({ x: 1, y: 1 }, { x: -5, y: 9 })).toEqual(ref);
    expect(sub({ x: 8, y: -20 }, { x: 2, y: -12 })).toEqual(ref);
  });

  it("отличает встречное направление от совпадающего", () => {
    expect(opposite(ref, { x: -6, y: 8 })).toBe(true);
    expect(codirected(ref, { x: -6, y: 8 })).toBe(false);
    expect(codirected(ref, { x: 3, y: -4 })).toBe(true);
  });

  it("совпадение длин не означает совпадения векторов", () => {
    expect(sameLength(ref, { x: 8, y: -6 })).toBe(true);
    expect(codirected(ref, { x: 8, y: -6 })).toBe(false);
    expect(opposite(ref, { x: 8, y: -6 })).toBe(false);
  });

  it("нулевой вектор не сонаправлен ничему, включая себя", () => {
    const zero = { x: 0, y: 0 };
    expect(codirected(zero, ref)).toBe(false);
    expect(opposite(zero, zero)).toBe(false);
    expect(norm(zero)).toBe(0);
  });
});

describe("подписи", () => {
  it("печатает отрицательные координаты настоящим минусом", () => {
    expect(row({ x: -3, y: 5 })).toBe("(−3, 5)");
  });

  it("не ставит «≈» там, где длина целая", () => {
    expect(lengthIsExact({ x: 5, y: -12 })).toBe(true);
    expect(lengthLabel({ x: 5, y: -12 })).toBe("13");
    expect(lengthIsExact({ x: 2, y: 2 })).toBe(false);
    expect(lengthLabel({ x: 2, y: 2 })).toBe("2,8");
    expect(lengthLabel({ x: 2, y: 2 }, ".")).toBe("2.8");
  });

  it("склоняет единицу измерения при числе", () => {
    const cell = (n: number) => plural(n, "клетка", "клетки", "клеток");
    expect(cell(1)).toBe("клетка");
    expect(cell(3)).toBe("клетки");
    expect(cell(5)).toBe("клеток");
    expect(cell(11)).toBe("клеток");
    expect(cell(21)).toBe("клетка");
    // Дробное число всегда просит родительный падеж единственного числа.
    expect(cell(3.2)).toBe("клетки");
  });
});

describe("стрелка", () => {
  it("укорачивает древко под наконечник", () => {
    const s = shaft(0, 0, 100, 0);
    expect(s.x2).toBeLessThan(100);
    expect(s.x2).toBeGreaterThan(80);
  });

  it("схлопывает древко и наконечник у вектора нулевой длины", () => {
    expect(shaft(50, 50, 50, 50)).toEqual({ x1: 50, y1: 50, x2: 50, y2: 50 });
    expect(head(50, 50, 50, 50)).toBe("");
  });

  it("строит наконечник из трёх точек", () => {
    expect(head(0, 0, 60, 0).split(" ")).toHaveLength(3);
  });
});

describe("проекция пространства", () => {
  it("оставляет ось Oz вертикальной при любом повороте", () => {
    const origin = project({ x: 0, y: 0, z: 0 }, 0, 20);
    for (const azimuth of [0, 0.7, 2.4, -1.9]) {
      const up = project({ x: 0, y: 0, z: 5 }, azimuth, 20);
      expect(up.x).toBeCloseTo(origin.x, 9);
      expect(up.y).toBeLessThan(origin.y);
    }
  });

  it("разводит оси Ox и Oy в разные стороны на стартовом повороте", () => {
    const start = (35 * Math.PI) / 180;
    const origin = project({ x: 0, y: 0, z: 0 }, start, 20);
    const ox = project({ x: 5, y: 0, z: 0 }, start, 20);
    const oy = project({ x: 0, y: 5, z: 0 }, start, 20);
    expect(ox.x).toBeLessThan(origin.x);
    expect(oy.x).toBeGreaterThan(origin.x);
    expect(ox.y).toBeGreaterThan(origin.y);
    expect(oy.y).toBeGreaterThan(origin.y);
  });
});
