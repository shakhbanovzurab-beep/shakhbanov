import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { MathNotes } from "./MathNotes";

/**
 * Пояснения к частям формулы с точки зрения читателя.
 *
 * Положение плашки здесь не проверяется и не может быть проверено: в jsdom у
 * элементов нулевой размер, а расчёт идёт через `getBoundingClientRect`.
 * Проверяется то, что от размеров не зависит — появление, текст, исчезновение
 * и доступность с клавиатуры.
 */

afterEach(cleanup);

function formula(note = "Новый объект, который классифицируем") {
  return render(
    <>
      <p>
        До формулы{" "}
        <span data-note={note} tabIndex={0} role="note">
          u
        </span>{" "}
        после формулы
      </p>
      <MathNotes />
    </>,
  );
}

describe("подсказки к формуле", () => {
  it("показывает пояснение при наведении", () => {
    formula();
    fireEvent.pointerOver(screen.getByRole("note"));

    const tip = document.querySelector(".math-note");
    expect(tip?.textContent).toBe("Новый объект, который классифицируем");
    expect((tip as HTMLElement).dataset.shown).toBe("true");
  });

  it("прячет пояснение, когда указатель ушёл", () => {
    formula();
    const target = screen.getByRole("note");
    fireEvent.pointerOver(target);
    fireEvent.pointerOut(target);

    expect((document.querySelector(".math-note") as HTMLElement).dataset.shown).toBeUndefined();
  });

  it("показывает пояснение по фокусу, а не только мышью", () => {
    formula();
    fireEvent.focusIn(screen.getByRole("note"));
    expect(document.querySelector(".math-note")?.textContent).toBe(
      "Новый объект, который классифицируем",
    );
  });

  it("прячет пояснение при прокрутке", () => {
    formula();
    fireEvent.pointerOver(screen.getByRole("note"));
    fireEvent.scroll(window);

    expect((document.querySelector(".math-note") as HTMLElement).dataset.shown).toBeUndefined();
  });

  it("не заводит плашку на странице без формул", () => {
    render(<MathNotes />);
    expect(document.querySelector(".math-note")).toBeNull();
  });

  it("убирает плашку за собой", () => {
    const view = formula();
    fireEvent.pointerOver(screen.getByRole("note"));
    expect(document.querySelector(".math-note")).not.toBeNull();

    view.unmount();
    expect(document.querySelector(".math-note")).toBeNull();
  });
});
