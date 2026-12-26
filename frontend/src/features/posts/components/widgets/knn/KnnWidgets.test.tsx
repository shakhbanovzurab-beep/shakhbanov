import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { CurseBoard } from "./CurseBoard";
import { KnnBoard } from "./KnnBoard";
import { RegressionBoard } from "./RegressionBoard";
import { ScalingBoard } from "./ScalingBoard";

/**
 * Доски о ближайших соседях с точки зрения читателя.
 *
 * Формулы проверены отдельно, в `lib/knn.test.ts`. Здесь — что ручка
 * соединена с табло и что происходит именно та закономерность, ради которой
 * доска стоит в статье. Доска, где ползунок ничего не меняет, хуже её
 * отсутствия: читатель решит, что алгоритму это и правда безразлично.
 */

afterEach(cleanup);

/** Пробелы в разрядах чисел неразрывные — для сравнения приводим их к обычным. */
function plain(value: string): string {
  return value.replace(/[\u00a0\u202f\u2009]/g, " ");
}

/** Значение ячейки табло по её подписи. */
function readout(label: string): string {
  const term = screen.getAllByText(label).find((node) => node.tagName === "DT");
  if (term === undefined) throw new Error(`нет ячейки «${label}»`);
  const value = term.nextElementSibling;
  if (value === null) throw new Error(`у ячейки «${label}» нет значения`);
  return value.textContent ?? "";
}

/**
 * Передвинуть точку стрелками.
 *
 * Перетаскивание мышью здесь не проверяется и не может быть проверено: в
 * jsdom у элементов нулевой размер, а пересчёт координат идёт через
 * `getBoundingClientRect`. Клавиатура — вторая половина того же управления, и
 * именно ею блок проходят без мыши; сломайся она, заметить это иначе нечем.
 */
function nudge(key: string, times: number): void {
  const handle = screen.getByLabelText(/Новый объект/);
  for (let i = 0; i < times; i += 1) fireEvent.keyDown(handle, { key });
}

/** Сдвинуть ползунок, подпись которого начинается на `label`. */
function slide(label: string, value: number): void {
  const target = screen
    .getAllByRole("slider")
    .find((node) => (node.parentElement?.textContent ?? "").includes(label));
  if (target === undefined) throw new Error(`нет ползунка «${label}»`);
  fireEvent.change(target, { target: { value: String(value) } });
}

describe("соседи и граница", () => {
  it("меняет число отрезков вместе с k", () => {
    const { container } = render(<KnnBoard locale="ru" />);
    expect(container.querySelectorAll(".knn-link")).toHaveLength(3);

    slide("Сколько соседей", 7);
    expect(container.querySelectorAll(".knn-link")).toHaveLength(7);
  });

  it("предупреждает о переобучении при k = 1", () => {
    render(<KnnBoard locale="ru" />);
    slide("Сколько соседей", 1);
    expect(screen.getByRole("status").textContent).toContain("островками");
  });

  it("предупреждает о слишком простой модели при большом k", () => {
    render(<KnnBoard locale="ru" />);
    slide("Сколько соседей", 15);
    expect(screen.getByRole("status").textContent).toContain("разгладилась");
  });

  it("двигает точку стрелками и пересчитывает соседей", () => {
    render(<KnnBoard locale="ru" />);
    expect(readout("Где стоит объект")).toBe("4.8 · 5.8");

    nudge("ArrowRight", 5);
    nudge("ArrowUp", 3);
    expect(readout("Где стоит объект")).toBe("5.8 · 6.4");
  });

  it("не пускает точку за край холста", () => {
    render(<KnnBoard locale="ru" />);
    // Заливку убираем не ради красоты: иначе каждое нажатие перерисовывает
    // тысячу шестьсот ячеек, и полсотни нажатий не укладываются в тест.
    fireEvent.click(screen.getByText("Только точки"));

    nudge("ArrowLeft", 40);
    nudge("ArrowDown", 40);
    // Границы области: x от 0, y от 1.5.
    expect(readout("Где стоит объект")).toBe("0.0 · 1.5");
  });

  it("меняет состав соседей от смены метрики", () => {
    render(<KnnBoard locale="ru" />);
    const euclid = readout("Дальний из k");

    fireEvent.click(screen.getByText("Манхэттен"));
    // Манхэттен складывает разности по осям, Евклид берёт корень из суммы
    // квадратов: расстояния до тех же точек считаются иначе.
    expect(readout("Дальний из k")).not.toBe(euclid);
  });

  it("разводит ничью весом по расстоянию", () => {
    render(<KnnBoard locale="ru" />);
    slide("Сколько соседей", 2);

    // Ничья возможна не на каждом положении, но переключение веса обязано
    // менять голоса: равные единицы превращаются в разные доли.
    const uniform = readout("Голоса");
    fireEvent.click(screen.getByText("По расстоянию"));
    expect(readout("Голоса")).not.toBe(uniform);
  });

  it("убирает заливку границы, когда её не просят", () => {
    const { container } = render(<KnnBoard locale="ru" />);
    expect(container.querySelectorAll(".knn-cell").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByText("Только точки"));
    expect(container.querySelectorAll(".knn-cell")).toHaveLength(0);
  });

  it("говорит, что ответ выдан вдали от обоих облаков", () => {
    render(<KnnBoard locale="ru" />);
    fireEvent.click(screen.getByText("Только точки"));
    nudge("ArrowRight", 26);
    nudge("ArrowDown", 22);
    expect(screen.getByRole("status").textContent).toContain("не умеет говорить «не знаю»");
  });
});

describe("масштаб признаков", () => {
  it("рисует одну выборку в двух системах координат", () => {
    render(<ScalingBoard locale="ru" />);
    expect(screen.getByText("Как есть: рубли и годы")).toBeTruthy();
    expect(screen.getByText("После стандартизации")).toBeTruthy();
  });

  it("расходится в ответах там, где шкала решает за содержание", () => {
    render(<ScalingBoard locale="ru" />);
    // Исходное положение точки: доход 70 000 ₽, стаж 13 лет.
    expect(plain(readout("Заявка"))).toBe("70 000 ₽ · 13 лет");

    // Стаж тринадцать лет — это уверенно «одобрено» по смыслу данных.
    expect(readout("Ответ после масштабирования")).toBe("одобрено");
    // А без масштабирования ответ задаёт доход, и он другой.
    expect(readout("Ответ без масштабирования")).toBe("отказ");
    expect(screen.getByRole("status").textContent).toContain("разные ответы");
  });

  it("двигает заявку стрелками", () => {
    render(<ScalingBoard locale="ru" />);
    const handle = screen.getByLabelText(/Заявка/);
    for (let i = 0; i < 4; i += 1) fireEvent.keyDown(handle, { key: "ArrowRight" });
    expect(plain(readout("Заявка"))).toBe("72 000 ₽ · 13 лет");
  });

  it("считает голоса по обе стороны", () => {
    render(<ScalingBoard locale="ru" />);
    expect(readout("Голоса без масштабирования")).toMatch(/^\d+ : \d+$/);
    expect(readout("Голоса после")).toMatch(/^\d+ : \d+$/);
  });
});

describe("проклятие размерности", () => {
  it("сближает ближнего и дальнего с ростом числа признаков", () => {
    render(<CurseBoard locale="ru" />);
    const low = Number(readout("Контраст"));

    slide("Сколько признаков", 200);
    const high = Number(readout("Контраст"));

    expect(low).toBeGreaterThan(high);
    expect(high).toBeLessThan(1);
  });

  it("меняет вывод вместе с размерностью", () => {
    render(<CurseBoard locale="ru" />);
    expect(screen.getByRole("status").textContent).toContain("значит ровно то, что значит");

    slide("Сколько признаков", 200);
    expect(screen.getByRole("status").textContent).toContain("почти сравнялись");
  });
});

describe("регрессия на соседях", () => {
  it("предсказывает среднее по соседям", () => {
    render(<RegressionBoard locale="ru" />);
    expect(readout("Площадь")).toBe("55 м²");
    // Три ближайшие к 55 м²: сама 55 (6.7), затем 52 (6.9) и 60 (7.4).
    // Среднее — ровно 7.00.
    expect(readout("Прогноз")).toBe("7.00 млн");
  });

  it("упирается в потолок за краем данных", () => {
    render(<RegressionBoard locale="ru" />);
    const handle = screen.getByLabelText(/Квартира/);
    for (let i = 0; i < 30; i += 1) fireEvent.keyDown(handle, { key: "ArrowRight" });

    expect(readout("Площадь")).toBe("85 м²");
    expect(screen.getByRole("status").textContent).toContain("не экстраполирует");

    // Ещё двадцать метров вправо — прогноз не меняется вовсе.
    const frozen = readout("Прогноз");
    for (let i = 0; i < 20; i += 1) fireEvent.keyDown(handle, { key: "ArrowRight" });
    expect(readout("Площадь")).toBe("105 м²");
    expect(readout("Прогноз")).toBe(frozen);
  });

  it("сглаживает ступени весом по расстоянию", () => {
    render(<RegressionBoard locale="ru" />);
    const plain = readout("Прогноз");
    fireEvent.click(screen.getByText("Надарая — Ватсон"));
    expect(readout("Прогноз")).not.toBe(plain);
  });
});
