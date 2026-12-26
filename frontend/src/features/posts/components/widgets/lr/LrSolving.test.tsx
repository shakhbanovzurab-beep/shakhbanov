import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ConditionBoard } from "./ConditionBoard";
import { DescentBoard } from "./DescentBoard";
import { NormalBoard } from "./NormalBoard";
import { SvdBoard } from "./SvdBoard";

/**
 * Доски о линейной регрессии с точки зрения читателя: как решается подгонка.
 *
 * Формулы проверены отдельно, в `lib/regression.test.ts`. Здесь — что ручка
 * соединена с табло и что на доске происходит именно та закономерность, ради
 * которой она стоит в статье. Как подгонку читать, проверяет
 * `LrReading.test.tsx`.
 */

afterEach(cleanup);

function readout(label: string): string {
  const term = screen.getAllByText(label).find((node) => node.tagName === "DT");
  if (term === undefined) throw new Error(`нет ячейки «${label}»`);
  const value = term.nextElementSibling;
  if (value === null) throw new Error(`у ячейки «${label}» нет значения`);
  return value.textContent ?? "";
}

function slide(label: string, value: number): void {
  const target = screen
    .getAllByRole("slider")
    .find((node) => (node.parentElement?.textContent ?? "").includes(label));
  if (target === undefined) throw new Error(`нет ползунка «${label}»`);
  fireEvent.change(target, { target: { value: String(value) } });
}

describe("мультиколлинеарность", () => {
  it("держит квадрат обусловленности в соседней ячейке", () => {
    render(<ConditionBoard locale="ru" />);
    // Обе величины показаны с двумя знаками намеренно: утверждение «ровно
    // квадрат» читатель обязан иметь возможность проверить в уме, а с нулём
    // знаков 1.4 и 2 этого сделать нельзя.
    const x = Number(readout("Обусловленность X"));
    const gram = Number(readout("Обусловленность XᵀX"));
    expect(Math.abs(gram - x * x)).toBeLessThan(0.02);
  });

  it("не срезает облако окном осей на сильной связи", () => {
    const { container } = render(<ConditionBoard locale="ru" />);
    slide("Связь признаков", 0.999);

    // При связи 0.999 оценки разбегаются до −3.3…2.2 и −0.2…5.4. Если хоть
    // одна точка легла на самый край холста, окно ей мало.
    const inside = [...container.querySelectorAll(".lr-draw")].every((node) => {
      const cx = Number(node.getAttribute("cx"));
      const cy = Number(node.getAttribute("cy"));
      return cx > 75 && cx < 439 && cy > 53 && cy < 387;
    });
    expect(inside).toBe(true);
  });

  it("растягивает облако вдоль постоянной суммы при сильной связи", () => {
    render(<ConditionBoard locale="ru" />);
    slide("Связь признаков", 0.995);

    const one = Number(readout("Разброс β₁"));
    const sum = Number(readout("Разброс суммы β₁ + β₂"));
    // Данные знают сумму и не знают слагаемых.
    expect(one).toBeGreaterThan(sum * 3);
    expect(screen.getByRole("status").textContent).toContain("вытянулось в полосу");
  });

  it("почти не портит прогноз при этом", () => {
    render(<ConditionBoard locale="ru" />);
    const calm = Number(readout("Ошибка прогноза"));
    slide("Связь признаков", 0.995);
    const tight = Number(readout("Ошибка прогноза"));

    // Главный и обычно умалчиваемый факт: предсказание не страдает.
    expect(tight).toBeLessThan(calm * 1.4);
  });

  it("стягивает облако гребнем", () => {
    render(<ConditionBoard locale="ru" />);
    slide("Связь признаков", 0.995);
    const loose = Number(readout("Разброс β₁"));

    slide("Гребень", 20);
    expect(Number(readout("Разброс β₁"))).toBeLessThan(loose / 2);
    expect(screen.getByRole("status").textContent).toContain("стягивает полосу");
  });
});

describe("нормальные уравнения", () => {
  it("собирает обе матрицы из настоящих сумм", () => {
    render(<NormalBoard locale="ru" />);
    // Три точки: (20, 30), (50, 55), (80, 62).
    // Σx = 150, Σx² = 400 + 2500 + 6400 = 9300,
    // Σy = 147, Σxy = 600 + 2750 + 4960 = 8310.
    expect(readout("XᵀX")).toBe("[3, 150.0; 150.0, 9300]");
    expect(readout("Xᵀy")).toBe("[147.0; 8310]");
  });

  it("ставит и убирает точки с клавиатуры", () => {
    // Мышью в jsdom не проверить: у элемента нулевой размер, а пересчёт
    // координат идёт через getBoundingClientRect. Клавиатура — вторая
    // половина того же управления, и именно ею доску проходят без мыши.
    render(<NormalBoard locale="ru" />);
    const field = screen.getByLabelText(/Поле точек/);

    // Прицел стоит в середине поля, в четырёх шагах от точки (50, 55):
    // Enter прямо здесь убрал бы её, а не поставил новую. Отходим ниже.
    for (let i = 0; i < 8; i += 1) fireEvent.keyDown(field, { key: "ArrowDown" });
    fireEvent.keyDown(field, { key: "Enter" });
    expect(readout("Точек")).toBe("4");

    // Второй Enter на том же месте убирает только что поставленную точку.
    fireEvent.keyDown(field, { key: "Enter" });
    expect(readout("Точек")).toBe("3");
  });

  it("сообщает о вырожденной задаче вместо выдуманных чисел", () => {
    render(<NormalBoard locale="ru" />);
    const field = screen.getByLabelText(/Поле точек/);
    const go = (key: string, times: number) => {
      for (let i = 0; i < times; i += 1) fireEvent.keyDown(field, { key });
    };

    // Прицел стоит в (50, 50). Снимаем точку (50, 55), затем (20, 30):
    // остаётся одна, и решения у задачи больше нет.
    go("ArrowUp", 2);
    fireEvent.keyDown(field, { key: "Enter" });
    go("ArrowLeft", 15);
    go("ArrowDown", 12);
    fireEvent.keyDown(field, { key: "Enter" });

    expect(readout("Точек")).toBe("1");
    // Через одну точку проходит бесконечно много прямых. Доска обязана это
    // сказать, а не выдать какие-то числа.
    expect(readout("Наклон β₁")).toBe("—");
    expect(readout("Свободный член β₀")).toBe("—");
    expect(screen.getByRole("status").textContent).toContain("бесконечно много");
  });

  it("возвращает исходные точки кнопкой", () => {
    render(<NormalBoard locale="ru" />);
    fireEvent.click(screen.getByText("Начать заново"));
    expect(readout("Точек")).toBe("3");
  });
});

describe("спуск по регрессии", () => {
  it("уменьшает ошибку шагами", () => {
    render(<DescentBoard locale="ru" />);
    const start = Number(readout("Средний квадрат"));
    expect(readout("Итерация")).toBe("0");

    fireEvent.click(screen.getByText("100 шагов"));
    expect(readout("Итерация")).toBe("100");
    expect(Number(readout("Средний квадрат"))).toBeLessThan(start);
  });

  it("приходит туда же, где стоит закрытое решение", () => {
    render(<DescentBoard locale="ru" />);
    // Вытянутость чаши здесь 501, поэтому тысячи шагов и нужны: признак не
    // приведён к общему масштабу, и это ровно тот эффект, о котором доска.
    for (let i = 0; i < 20; i += 1) fireEvent.click(screen.getByText("100 шагов"));

    // Смысл доски именно в этом: итерации не дают ничего сверх формулы.
    expect(Number(readout("Выше минимума на"))).toBeLessThan(0.01);
    expect(screen.getByRole("status").textContent).toContain("закрытое решение");
  });

  it("сбрасывает ход при движении ползунка", () => {
    render(<DescentBoard locale="ru" />);
    fireEvent.click(screen.getByText("10 шагов"));
    expect(readout("Итерация")).toBe("10");

    slide("Наклон β₁", 3);
    expect(readout("Итерация")).toBe("0");
  });
});

describe("геометрия разложения", () => {
  it("рисует четыре панели", () => {
    const { container } = render(<SvdBoard locale="ru" />);
    expect(container.querySelectorAll(".lr-ellipse")).toHaveLength(4);
  });

  it("держит числа, сверенные с numpy", () => {
    render(<SvdBoard locale="ru" />);
    // Двенадцать студентов: σ₁ = 23.2577, σ₂ = 1.0391, отношение 22.38.
    expect(Number(readout("σ₁ — длинная полуось"))).toBeCloseTo(23.258, 2);
    expect(Number(readout("σ₂ — короткая полуось"))).toBeCloseTo(1.039, 2);
    expect(Number(readout("Вытянутость σ₁/σ₂"))).toBeCloseTo(22.4, 1);
  });

  it("показывает квадрат обусловленности у XᵀX", () => {
    render(<SvdBoard locale="ru" />);
    const kappa = Number(readout("Вытянутость σ₁/σ₂"));
    expect(Number(readout("Она же у XᵀX"))).toBeCloseTo(kappa * kappa, -1);
  });

  it("выпрямляет эллипс центрированием признака", () => {
    render(<SvdBoard locale="ru" />);
    const before = Number(readout("Вытянутость σ₁/σ₂"));

    fireEvent.click(screen.getByText("они же, признак центрирован"));
    expect(Number(readout("Вытянутость σ₁/σ₂"))).toBeLessThan(before / 10);
    expect(screen.getByRole("status").textContent).toContain("почти круглый");
  });

  it("растягивает эллипс на выборке с далёким признаком", () => {
    render(<SvdBoard locale="ru" />);
    fireEvent.click(screen.getByText("три квартиры"));
    // Тот самый пример из статьи: 334 у X и 111 659 у XᵀX.
    expect(Number(readout("Вытянутость σ₁/σ₂"))).toBeCloseTo(334.2, 0);
    expect(screen.getByRole("status").textContent).toContain("сотни раз");
  });
});
