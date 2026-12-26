import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { BatchBoard } from "./BatchBoard";
import { LandscapeBoard } from "./LandscapeBoard";
import { OptimizerBoard } from "./OptimizerBoard";

/**
 * Доски о градиентном спуске с точки зрения читателя.
 *
 * Формулы проверены отдельно, в `lib/gd.test.ts`. Здесь — что ручка соединена
 * с табло и что на доске происходит именно та закономерность, ради которой
 * она стоит в статье. Доска, где ползунок ничего не меняет, хуже её
 * отсутствия: читатель решит, что алгоритму это и правда безразлично.
 */

afterEach(cleanup);

/** Значение ячейки табло по её подписи. */
function readout(label: string): string {
  const term = screen.getAllByText(label).find((node) => node.tagName === "DT");
  if (term === undefined) throw new Error(`нет ячейки «${label}»`);
  const value = term.nextElementSibling;
  if (value === null) throw new Error(`у ячейки «${label}» нет значения`);
  return value.textContent ?? "";
}

/** Сдвинуть ползунок, подпись которого начинается на `label`. */
function slide(label: string, value: number): void {
  const target = screen
    .getAllByRole("slider")
    .find((node) => (node.parentElement?.textContent ?? "").includes(label));
  if (target === undefined) throw new Error(`нет ползунка «${label}»`);
  fireEvent.change(target, { target: { value: String(value) } });
}

describe("ландшафт потерь", () => {
  it("показывает вытянутость чаши и порог устойчивости числами", () => {
    render(<LandscapeBoard locale="ru" />);
    // Те же числа, что выписаны в статье: κ = 46.1, порог 2/λmax = 0.1803.
    expect(readout("Вытянутость чаши (κ)")).toBe("46.1");
    expect(readout("Порог устойчивости (2/λmax)")).toBe("0.1803");
  });

  it("выпрямляет чашу, когда признак центрирован", () => {
    render(<LandscapeBoard locale="ru" />);
    fireEvent.click(screen.getByText("центрирован"));
    // Сумма x обращается в ноль, матрица вторых производных диагональна:
    // 2 против 4/3, то есть вытянутость ровно полтора.
    expect(readout("Вытянутость чаши (κ)")).toBe("1.5");
    expect(readout("Порог устойчивости (2/λmax)")).toBe("1.0000");
  });

  it("предупреждает, когда шаг переходит порог устойчивости", () => {
    render(<LandscapeBoard locale="ru" />);
    slide("Скорость обучения", 0.2);
    expect(screen.getByRole("status").textContent).toContain("выше порога устойчивости");
  });

  it("не объявляет спуск идущим, пока его не запустили", () => {
    render(<LandscapeBoard locale="ru" />);
    expect(readout("Итерация")).toBe("0");
    expect(screen.getByRole("status").textContent).toContain("Спуск ещё не начат");

    fireEvent.click(screen.getByText("Шаг"));
    expect(screen.getByRole("status").textContent).toContain("Спуск идёт");
  });

  it("делает шаг по кнопке и двигает табло", () => {
    render(<LandscapeBoard locale="ru" />);
    expect(readout("Итерация")).toBe("0");
    expect(readout("Где стоим")).toBe("w = 0.000 · b = 0.000");

    fireEvent.click(screen.getByText("Шаг"));
    expect(readout("Итерация")).toBe("1");
    // Первый шаг разобран в статье вручную: w = 1.8667, b = 0.8.
    expect(readout("Где стоим")).toBe("w = 1.867 · b = 0.800");
  });

  it("сбрасывает спуск в начальную точку", () => {
    render(<LandscapeBoard locale="ru" />);
    fireEvent.click(screen.getByText("Шаг"));
    fireEvent.click(screen.getByText("Сброс"));
    expect(readout("Итерация")).toBe("0");
    expect(readout("Потери")).toBe("18.6667");
  });

  it("двигает начальную точку стрелками и пересчитывает потери", () => {
    render(<LandscapeBoard locale="ru" />);
    const handle = screen.getByLabelText(/Начальные параметры/);
    for (let i = 0; i < 5; i += 1) fireEvent.keyDown(handle, { key: "ArrowRight" });

    expect(readout("Где стоим")).toBe("w = 0.500 · b = 0.000");
    // Потери при w = 0.5, b = 0: промахи 1.5, 3 и 4.5.
    expect(readout("Потери")).toBe("10.5000");
  });

  it("расходится, когда шаг слишком велик", () => {
    const { container } = render(<LandscapeBoard locale="ru" />);
    slide("Скорость обучения", 0.22);
    for (let i = 0; i < 40; i += 1) fireEvent.click(screen.getByText("Шаг"));
    expect(container.querySelector(".mtb-cell[data-tone='warn']")).not.toBeNull();
  });
});

describe("правила шага наперегонки", () => {
  it("рисует четыре траектории", () => {
    const { container } = render(<OptimizerBoard locale="ru" />);
    const methods = [...container.querySelectorAll(".gd-racer")].map((node) =>
      node.getAttribute("data-method"),
    );
    expect(methods).toEqual(["plain", "momentum", "nesterov", "adam"]);
  });

  it("ставит инерцию позади обычного спуска на коротком забеге", () => {
    render(<OptimizerBoard locale="ru" />);
    slide("Сколько итераций", 60);
    expect(Number(readout("Momentum"))).toBeGreaterThan(Number(readout("обычный")));
    expect(screen.getByRole("status").textContent).toContain("инерция проигрывает");
  });

  it("переворачивает картину на длинном забеге", () => {
    render(<OptimizerBoard locale="ru" />);
    slide("Сколько итераций", 300);
    expect(Number(readout("Momentum"))).toBeLessThan(Number(readout("обычный")));
    expect(Number(readout("Nesterov"))).toBeLessThan(Number(readout("обычный")));
  });

  it("называет лидера и меняет его по ходу забега", () => {
    render(<OptimizerBoard locale="ru" />);
    // На вытянутой чаше при этом шаге впереди Nesterov — и на тридцати
    // итерациях, и на трёхстах. Табло обязано называть его, а не молчать.
    slide("Сколько итераций", 30);
    expect(readout("Впереди")).toBe("Nesterov");

    slide("Сколько итераций", 300);
    expect(readout("Впереди")).toBe("Nesterov");
  });

  it("меняет исход вместе со скоростью обучения", () => {
    render(<OptimizerBoard locale="ru" />);
    const before = readout("обычный");
    slide("Скорость обучения", 0.14);
    expect(readout("обычный")).not.toBe(before);
  });
});

describe("размер батча", () => {
  it("делит один бюджет на разное число шагов", () => {
    render(<BatchBoard locale="ru" />);
    // Бюджет по умолчанию — десять полных проходов по выборке из шестидесяти.
    expect(readout("полный батч (60)")).toBe("10 шагов");
    expect(readout("мини-батч (10)")).toBe("60 шагов");
    expect(readout("SGD (1)")).toBe("600 шагов");
  });

  /** Разрыв до дна из подписи под значением ячейки. */
  function gap(label: string): number {
    const term = screen.getAllByText(label).find((node) => node.tagName === "DT");
    const hint = term?.parentElement?.querySelector(".mtb-hint")?.textContent ?? "";
    return Number(hint.split(":")[1]);
  }

  it("оставляет полный батч далеко позади при малом бюджете", () => {
    render(<BatchBoard locale="ru" />);
    slide("Бюджет", 60 * 10);

    // Десять проходов по выборке: полный батч успел десять шагов и всё ещё
    // на порядок дальше от дна, чем мини-батч со своими шестьюдесятью.
    expect(gap("полный батч (60)")).toBeGreaterThan(gap("мини-батч (10)") * 10);
    expect(gap("мини-батч (10)")).toBeLessThan(1);
    expect(screen.getByRole("status").textContent).toContain("полный батч не успел");
  });

  it("сажает полный батч ровно в дно, а дроблёный оставляет дрожать", () => {
    render(<BatchBoard locale="ru" />);
    slide("Бюджет", 60 * 120);

    // Точный градиент гасит шаг у дна; шумный — не гаснет никогда.
    expect(gap("полный батч (60)")).toBeLessThan(1e-3);
    expect(gap("мини-батч (10)")).toBeGreaterThan(1e-2);
    expect(gap("SGD (1)")).toBeGreaterThan(gap("мини-батч (10)"));
    expect(screen.getByRole("status").textContent).toContain("живёт в облачке");
  });

  it("раздувает облачко вместе со скоростью обучения", () => {
    // Радиус облачка задаёт шаг: это и есть довод в пользу расписаний
    // скорости обучения, и он обязан быть виден на доске, а не только в тексте.
    render(<BatchBoard locale="ru" />);
    slide("Бюджет", 60 * 120);
    slide("Скорость обучения", 0.01);
    const small = gap("мини-батч (10)");

    slide("Скорость обучения", 0.04);
    expect(gap("мини-батч (10)")).toBeGreaterThan(small * 3);
  });

  it("разносит SGD на шаге, на котором полный батч спокойно сходится", () => {
    render(<BatchBoard locale="ru" />);
    slide("Бюджет", 60 * 120);
    slide("Скорость обучения", 0.09);

    // Порог устойчивости зависит не только от рельефа, но и от размера батча:
    // у одного примера кривизна своя, и она заметно больше усреднённой.
    expect(gap("полный батч (60)")).toBeLessThan(1e-3);
    expect(screen.getAllByText("SGD (1)").length).toBeGreaterThan(0);
    const hint = screen
      .getAllByText("SGD (1)")
      .find((node) => node.tagName === "DT")
      ?.parentElement?.querySelector(".mtb-hint")?.textContent ?? "";
    expect(hint).toContain("∞");
  });
});
