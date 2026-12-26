import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { AnscombeBoard } from "./AnscombeBoard";
import { KindsBoard } from "./KindsBoard";
import { OutlierBoard } from "./OutlierBoard";
import { SquaresBoard } from "./SquaresBoard";
import { StoryBoard } from "./StoryBoard";

/**
 * Доски о линейной регрессии с точки зрения читателя.
 *
 * Формулы проверены отдельно, в `lib/regression.test.ts`. Здесь — что ручка
 * соединена с табло и что на доске происходит именно та закономерность, ради
 * которой она стоит в статье.
 */

/**
 * Доски о линейной регрессии с точки зрения читателя: как читать подгонку.
 *
 * Формулы проверены отдельно, в `lib/regression.test.ts`. Здесь — что ручка
 * соединена с табло и что на доске происходит именно та закономерность, ради
 * которой она стоит в статье. Как подгонка решается, проверяет
 * `LrSolving.test.tsx`.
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

describe("квадраты остатков", () => {
  it("рисует по квадрату на каждое наблюдение", () => {
    const { container } = render(<SquaresBoard locale="ru" />);
    expect(container.querySelectorAll(".lr-square")).toHaveLength(12);
  });

  it("обрезает квадраты рамкой поля", () => {
    // У дальнего наблюдения сторона квадрата в длину промаха, и он заведомо
    // шире поля. Без обрезки он выезжает на подписи осей.
    const { container } = render(<SquaresBoard locale="ru" />);
    const group = container.querySelector(".lr-square")?.parentElement;
    expect(group?.getAttribute("clip-path")).toMatch(/^url\(#lr-clip-/);
  });

  it("меняет квадраты на промахи по переключателю", () => {
    const { container } = render(<SquaresBoard locale="ru" />);
    fireEvent.click(screen.getByText("только промахи"));
    expect(container.querySelectorAll(".lr-square")).toHaveLength(0);
    expect(container.querySelectorAll(".lr-residual")).toHaveLength(12);
  });

  it("уменьшает сумму квадратов до минимума по кнопке", () => {
    render(<SquaresBoard locale="ru" />);
    const before = Number(readout("Сумма квадратов"));

    fireEvent.click(screen.getByText("Поставить лучшую прямую"));
    const after = Number(readout("Сумма квадратов"));

    expect(after).toBeLessThan(before);
    // Закрытое решение даёт 286.5 на этих данных; кнопка округляет ползунки
    // до их шага, поэтому сходится не до знака, а до десятых.
    expect(after).toBeGreaterThan(286);
    expect(after).toBeLessThan(288);
    expect(screen.getByRole("status").textContent).toContain("решение методом наименьших квадратов");
  });

  it("не даёт ползункам победить закрытое решение", () => {
    render(<SquaresBoard locale="ru" />);
    fireEvent.click(screen.getByText("Поставить лучшую прямую"));
    const best = Number(readout("Сумма квадратов"));

    // Любой сдвиг в любую сторону обязан ухудшить сумму: минимум ровно один.
    for (const slope of [4.5, 5.0]) {
      slide("Наклон", slope);
      expect(Number(readout("Сумма квадратов"))).toBeGreaterThan(best);
    }
  });

  it("считает R² согласованно с суммой квадратов", () => {
    render(<SquaresBoard locale="ru" />);
    fireEvent.click(screen.getByText("Поставить лучшую прямую"));
    expect(Number(readout("R²"))).toBeGreaterThan(0.79);
    expect(Number(readout("R²"))).toBeLessThan(0.8);
  });
});

describe("выброс и плечо", () => {
  it("говорит правду о стартовом положении, а не удобную неправду", () => {
    render(<OutlierBoard locale="ru" />);
    // Двенадцатый студент и в настоящих данных стоит у края по часам: плечо
    // 2.28, и наклоны расходятся уже здесь. Вердикт обязан это признавать.
    expect(Number(readout("Наклон по квадратам"))).toBeCloseTo(4.74, 1);
    expect(Number(readout("Наклон по модулям"))).toBeCloseTo(5.17, 1);
    expect(Number(readout("Плечо точки"))).toBeCloseTo(2.28, 1);
    expect(screen.getByRole("status").textContent).toContain("разошлись немного");
  });

  it("уводит прямую по квадратам за выбросом, а по модулям — нет", () => {
    render(<OutlierBoard locale="ru" />);
    const squares = Number(readout("Наклон по квадратам"));
    const absolute = Number(readout("Наклон по модулям"));

    const handle = screen.getByLabelText(/Двенадцатый студент/);
    // Вниз по отклику, оставаясь в середине облака по признаку.
    for (let i = 0; i < 40; i += 1) fireEvent.keyDown(handle, { key: "ArrowLeft" });
    for (let i = 0; i < 100; i += 1) fireEvent.keyDown(handle, { key: "ArrowDown" });

    const movedSquares = Number(readout("Наклон по квадратам"));
    const movedAbsolute = Number(readout("Наклон по модулям"));

    expect(Math.abs(movedSquares - squares)).toBeGreaterThan(
      Math.abs(movedAbsolute - absolute),
    );
  });

  it("предупреждает о большом плече на краю по признаку", () => {
    render(<OutlierBoard locale="ru" />);
    const handle = screen.getByLabelText(/Двенадцатый студент/);
    for (let i = 0; i < 60; i += 1) fireEvent.keyDown(handle, { key: "ArrowRight" });

    expect(Number(readout("Плечо точки"))).toBeGreaterThan(1.8);
  });
});

describe("квартет Анскомба", () => {
  it("показывает все четыре набора сразу", () => {
    const { container } = render(<AnscombeBoard locale="ru" />);
    expect(container.querySelectorAll(".lr-quartet figure")).toHaveLength(4);
  });

  it("не меняет ни одного числа при переключении набора", () => {
    render(<AnscombeBoard locale="ru" />);
    const snapshot = ["Наклон", "Свободный член", "R²", "Корреляция", "Среднее признака"].map(
      readout,
    );

    // Совпадение держится до второго знака — именно так и заявлял Анскомб.
    for (const id of ["I", "II", "III", "IV"]) {
      fireEvent.click(screen.getByText(id));
      const again = ["Наклон", "Свободный член", "R²", "Корреляция", "Среднее признака"].map(
        readout,
      );
      // Ради этого квартет и придуман: числа совпадают, картинки — нет.
      expect(again).toEqual(snapshot);
    }
  });

  it("показывает по одному набору, когда его выбрали", () => {
    const { container } = render(<AnscombeBoard locale="ru" />);
    fireEvent.click(screen.getByText("III"));
    expect(container.querySelectorAll(".lr-quartet figure")).toHaveLength(1);
  });
});

describe("четыре шага рассуждения", () => {
  it("начинает с горизонтали на средней цене", () => {
    render(<StoryBoard locale="ru" />);
    // Средняя цена девятнадцати квартир — 15.03 млн, и наклона у модели нет.
    expect(readout("Модель")).toBe("15.03");
    expect(Number(readout("Сумма квадратов"))).toBeCloseTo(858.8, 0);
    expect(Number(readout("R²"))).toBeCloseTo(0, 6);
  });

  it("показывает промахи отрезками на втором шаге", () => {
    const { container } = render(<StoryBoard locale="ru" />);
    expect(container.querySelectorAll(".lr-residual")).toHaveLength(0);

    fireEvent.click(screen.getByText("2. Промахи"));
    expect(container.querySelectorAll(".lr-residual")).toHaveLength(19);
  });

  it("роняет сумму квадратов на лучшей прямой", () => {
    render(<StoryBoard locale="ru" />);
    fireEvent.click(screen.getByText("3. Лучшая прямая"));

    // 858.8 → 59.7, то есть R² = 0.93. Эти числа стоят и в тексте статьи.
    expect(Number(readout("Сумма квадратов"))).toBeCloseTo(59.7, 0);
    expect(Number(readout("R²"))).toBeCloseTo(0.93, 2);
  });

  it("предупреждает о прогнозе за краем данных", () => {
    render(<StoryBoard locale="ru" />);
    fireEvent.click(screen.getByText("4. Прогноз"));
    slide("Спросим модель", 145);

    const term = screen.getAllByText("Ответ модели").find((node) => node.tagName === "DT");
    expect(term?.parentElement?.getAttribute("data-tone")).toBe("warn");
    expect(term?.parentElement?.querySelector(".mtb-hint")?.textContent).toContain("за пределами");
  });
});

describe("четыре вида модели", () => {
  it("меняет вклад балкона вместе с составом модели", () => {
    render(<KindsBoard locale="ru" />);
    // Балкон в одиночку — 2.10 млн; рядом с площадью — уже 0.85.
    expect(readout("Вклад балкона")).toBe("2.10");

    fireEvent.click(screen.getByText("Множественная"));
    expect(readout("Вклад балкона")).toBe("0.85");
    expect(screen.getByRole("status").textContent).toContain("ПРИ ОДИНАКОВОЙ ПЛОЩАДИ");
  });

  it("рисует одну прямую у непрерывной модели и две у остальных", () => {
    const { container } = render(<KindsBoard locale="ru" />);
    expect(container.querySelectorAll(".lr-line")).toHaveLength(2);

    fireEvent.click(screen.getByText("Непрерывный признак"));
    expect(container.querySelectorAll(".lr-line")).toHaveLength(1);
  });

  it("разводит наклоны взаимодействием", () => {
    render(<KindsBoard locale="ru" />);
    fireEvent.click(screen.getByText("Со взаимодействием"));

    // Без балкона метр стоит 0.160, с балконом 0.195 — наклоны разные.
    expect(readout("Вклад метра")).toBe("0.160 / 0.195");
    expect(readout("Читается как")).toBe("сам по себе — ничего");
  });
});
