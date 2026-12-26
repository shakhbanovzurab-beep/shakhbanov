import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { blockById } from "../../../lib/studio-lesson";
import { QuizBoard } from "./QuizBoard";

/**
 * Задания урока: то, что `StudioWidgets.test.tsx` проходит только верной
 * дорогой. Здесь — ошибки во множественном выборе и в поиске вранья, отказ
 * числового ответа и то, как варианты помечаются после ответа: разметку
 * читатель видит так же, как текст разбора.
 */

afterEach(cleanup);

const bare = (text: string): string => text.replace(/~/g, "").replace(/\s+/g, " ").trim();

const button = (text: string): HTMLButtonElement => {
  const wanted = bare(text);
  const found = screen.getAllByRole("button").find((node) => bare(node.textContent ?? "") === wanted);
  if (found === undefined) throw new Error(`нет кнопки «${wanted}»`);
  return found as HTMLButtonElement;
};

const zapis = () => {
  const block = blockById("zapis")!;
  const first = block.items[0]!;
  const second = block.items[1]!;
  if (first.kind !== "choice" || second.kind !== "multi") throw new Error("ожидались выбор и множественный выбор");
  return { block, first, second };
};

describe("выбор одного варианта", () => {
  it("после ошибки выбранный помечен неверным, а верный — верным", () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const { first } = zapis();
    const wrong = first.options.find((o) => !o.correct)!;
    const right = first.options.find((o) => o.correct)!;
    fireEvent.click(button(wrong.label.ru));
    expect(button(wrong.label.ru).className).toBe("sw-opt sw-opt-wrong");
    expect(button(right.label.ru).className).toBe("sw-opt sw-opt-right");
    expect(button(right.label.ru).disabled).toBe(false);
  });

  it("после верного ответа варианты больше не нажимаются", () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const { first } = zapis();
    fireEvent.click(button(first.options.find((o) => o.correct)!.label.ru));
    for (const option of first.options) expect(button(option.label.ru).disabled).toBe(true);
  });
});

describe("множественный выбор", () => {
  const toSecond = () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const { first, second } = zapis();
    fireEvent.click(button(first.options.find((o) => o.correct)!.label.ru));
    fireEvent.click(button("Дальше"));
    return second;
  };

  it("ответить нельзя, пока ничего не отмечено, и повторный щелчок снимает отметку", () => {
    const second = toSecond();
    const option = second.options[0]!;
    expect(button("Ответить").disabled).toBe(true);
    fireEvent.click(button(option.label.ru));
    expect(button(option.label.ru).className).toBe("sw-opt sw-opt-on");
    expect(button("Ответить").disabled).toBe(false);
    fireEvent.click(button(option.label.ru));
    expect(button(option.label.ru).className).toBe("sw-opt");
    expect(button("Ответить").disabled).toBe(true);
  });

  it("неверный набор разбирает верные варианты и ошибочно отмеченные, но не остальные", () => {
    const second = toSecond();
    const wrong = second.options.find((o) => !o.correct)!;
    const untouched = second.options.find((o) => !o.correct && o.id !== wrong.id)!;
    fireEvent.click(button(wrong.label.ru));
    fireEvent.click(button("Ответить"));

    expect(button(wrong.label.ru).className).toBe("sw-opt sw-opt-wrong");
    expect(screen.getByText(bare(wrong.why.ru))).toBeTruthy();
    for (const option of second.options.filter((o) => o.correct)) {
      expect(button(option.label.ru).className).toBe("sw-opt sw-opt-right");
      expect(screen.getByText(bare(option.why.ru))).toBeTruthy();
    }
    expect(screen.queryByText(bare(untouched.why.ru))).toBeNull();
    expect(button(untouched.label.ru).className).toBe("sw-opt");
  });

  it("блок без единой ошибки так и говорит, и кнопки «Дальше» в конце нет", () => {
    const second = toSecond();
    for (const option of second.options.filter((o) => o.correct)) fireEvent.click(button(option.label.ru));
    fireEvent.click(button("Ответить"));
    expect(screen.getByText("Блок пройден без единой ошибки.")).toBeTruthy();
    expect(screen.queryByText("Дальше")).toBeNull();
  });
});

describe("поиск вранья", () => {
  it("щелчок по верному утверждению разбирает его и помечает настоящее враньё", () => {
    render(<QuizBoard locale="ru" options={{ id: "adres" }} />);
    const spot = blockById("adres")!.items[0]!;
    if (spot.kind !== "spot") throw new Error("ожидался поиск");
    const honest = spot.claims.find((c) => !c.bad)!;
    const lie = spot.claims.find((c) => c.bad)!;
    fireEvent.click(button(honest.text.ru));

    expect(screen.getByText(bare(honest.why.ru))).toBeTruthy();
    expect(button(honest.text.ru).className).toBe("sw-claim sw-claim-miss");
    expect(button(lie.text.ru).className).toBe("sw-claim sw-claim-bad");
    expect(screen.queryByText("Дальше")).toBeNull();
  });
});

describe("числовой ответ", () => {
  const toNumber = () => {
    render(<QuizBoard locale="ru" options={{ id: "adres" }} />);
    const block = blockById("adres")!;
    const spot = block.items[0]!;
    const number = block.items[1]!;
    if (spot.kind !== "spot" || number.kind !== "number") throw new Error("ожидались поиск и число");
    fireEvent.click(button(spot.claims.find((c) => c.bad)!.text.ru));
    fireEvent.click(button("Дальше"));
    return number;
  };

  it("ответить нельзя, пока заполнены не все поля", () => {
    const number = toNumber();
    const fields = screen.getAllByRole("textbox");
    expect(fields).toHaveLength(number.slots.length);
    fireEvent.change(fields[0]!, { target: { value: "5" } });
    expect(button("Ответить").disabled).toBe(true);
  });

  it("неверное число говорит «не сходится», а новая правка это снимает", () => {
    const number = toNumber();
    const fields = screen.getAllByRole("textbox");
    fireEvent.change(fields[0]!, { target: { value: "1" } });
    fireEvent.change(fields[1]!, { target: { value: "1" } });
    fireEvent.click(button("Ответить"));
    expect(screen.getByText(bare(number.miss.ru))).toBeTruthy();

    fireEvent.change(fields[0]!, { target: { value: "2" } });
    expect(screen.queryByText(bare(number.miss.ru))).toBeNull();
  });
});
