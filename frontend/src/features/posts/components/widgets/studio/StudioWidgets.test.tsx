import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { blockById } from "../../../lib/studio-lesson";
import { CUT_REFERENCE, CUT_TAKES, SPEED_LIMIT, TAKE_DEFAULT } from "../../../lib/studio-scenes";
import { norm, same } from "../../../lib/vectors";
import { CutBoard } from "./CutBoard";
import { FinalBoard } from "./FinalBoard";
import { KeysBoard } from "./KeysBoard";
import { QuizBoard } from "./QuizBoard";
import { SpeedBoard } from "./SpeedBoard";
import { TakeBoard } from "./TakeBoard";
import { ViewsBoard } from "./ViewsBoard";

/**
 * Блоки урока с точки зрения читателя.
 *
 * Перетаскивание здесь не проверяется и не может быть проверено: в jsdom у
 * элементов нулевой размер, а холст переводит координаты указателя через
 * `getBoundingClientRect`. Поэтому тесты идут второй дорогой — счётчиками и
 * кнопками, — и это ровно та дорога, которой урок проходят с клавиатуры.
 * Если она сломается, блок останется непроходимым для части читателей, и
 * заметить это иначе нечем.
 */

afterEach(cleanup);

/**
 * Черта над вектором разрезает подпись на несколько узлов, поэтому искать
 * кнопку по тексту приходится по её содержимому целиком, без разметки черты.
 */
const bare = (text: string): string => text.replace(/~/g, "").replace(/\s+/g, " ").trim();

const clickText = (text: string | RegExp) => {
  if (typeof text !== "string") {
    fireEvent.click(screen.getByText(text));
    return;
  }
  const wanted = bare(text);
  const button = screen.getAllByRole("button").find((node) => bare(node.textContent ?? "") === wanted);
  if (button === undefined) throw new Error(`нет кнопки «${wanted}»`);
  fireEvent.click(button);
};

describe("дубль", () => {
  it("счётчик меняет команду, и это видно на панели", () => {
    render(<TakeBoard locale="ru" />);
    const plus = screen.getByLabelText("по горизонтали +1");
    fireEvent.click(plus);
    // Панель показывает длину: она обязана пересчитаться вместе с командой.
    expect(screen.getByText("насколько")).toBeTruthy();
    expect(screen.getByText(/вправо/)).toBeTruthy();
  });

  it("нулевая команда описывается словом «никуда», а не пустотой", () => {
    render(<TakeBoard locale="ru" />);
    for (let i = 0; i < TAKE_DEFAULT.x; i += 1) fireEvent.click(screen.getByLabelText("по горизонтали −1"));
    for (let i = 0; i < TAKE_DEFAULT.y; i += 1) fireEvent.click(screen.getByLabelText("по вертикали −1"));
    expect(screen.getByText("никуда")).toBeTruthy();
  });

  it("дубль можно прогнать, и блок сообщает об этом", async () => {
    render(<TakeBoard locale="ru" />);
    clickText("Прогнать дубль");
    expect(await screen.findByText("Прогнать ещё раз", {}, { timeout: 4000 })).toBeTruthy();
    expect(screen.getByText(/сдвинулись одинаково|разъехались/)).toBeTruthy();
  });
});

describe("монтажный лист", () => {
  it("сверка недоступна, пока разобраны не все карточки", () => {
    render(<CutBoard locale="ru" />);
    const check = screen.getByText("Сверить с опорным") as HTMLButtonElement;
    expect(check.disabled).toBe(true);
  });

  it("верная раскладка признаётся верной и открывает сведение стрелок", () => {
    render(<CutBoard locale="ru" />);
    for (const card of CUT_TAKES) {
      const equal = same(card.move, CUT_REFERENCE);
      const label = `Карточка с дублем ${equal ? "в «тот же»" : "в «другой»"}`;
      fireEvent.click(screen.getAllByLabelText(label)[0]!);
    }
    clickText("Сверить с опорным");
    expect(screen.getByText(/Все шесть на месте/)).toBeTruthy();
    expect(screen.getByText("Свести все стрелки в одну точку")).toBeTruthy();
  });

  it("ошибочная раскладка помечается и объясняется, а не просто отвергается", () => {
    render(<CutBoard locale="ru" />);
    // Всё в «тот же»: часть карточек обязана оказаться неверной.
    for (let i = 0; i < CUT_TAKES.length; i += 1) {
      fireEvent.click(screen.getAllByLabelText("Карточка с дублем в «тот же»")[0]!);
    }
    clickText("Сверить с опорным");
    expect(screen.getByText(/Не всё/)).toBeTruthy();
    const reversed = CUT_TAKES.find((c) => c.id === "reversed");
    expect(screen.getByText(reversed!.why.ru)).toBeTruthy();
  });
});

describe("задания", () => {
  it("неверный ответ разбирает именно тот вариант, который выбрали", () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const block = blockById("zapis")!;
    const item = block.items[0]!;
    if (item.kind !== "choice") throw new Error("ожидался выбор");
    const wrong = item.options.find((o) => !o.correct)!;
    clickText(wrong.label.ru);
    expect(screen.getByText(wrong.why.ru)).toBeTruthy();
  });

  it("вторая ошибка подряд добавляет подсказку", () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const item = blockById("zapis")!.items[0]!;
    if (item.kind !== "choice") throw new Error("ожидался выбор");
    const wrong = item.options.filter((o) => !o.correct);
    clickText(wrong[0]!.label.ru);
    expect(screen.queryByText(/Подсказка/)).toBeNull();
    clickText(wrong[1]!.label.ru);
    expect(screen.getByText(/Подсказка/)).toBeTruthy();
  });

  it("верный ответ показывает вывод и пускает дальше", () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const item = blockById("zapis")!.items[0]!;
    if (item.kind !== "choice") throw new Error("ожидался выбор");
    clickText(item.options.find((o) => o.correct)!.label.ru);
    expect(screen.getByText(item.recap.ru)).toBeTruthy();
    expect(screen.getByText("Дальше")).toBeTruthy();
  });

  it("после ошибки в конце блока появляется запасное задание", () => {
    render(<QuizBoard locale="ru" options={{ id: "zapis" }} />);
    const block = blockById("zapis")!;
    const first = block.items[0]!;
    if (first.kind !== "choice") throw new Error("ожидался выбор");

    clickText(first.options.find((o) => !o.correct)!.label.ru);
    clickText(first.options.find((o) => o.correct)!.label.ru);
    clickText("Дальше");

    // Второе задание блока — множественный выбор; закрываем его верно.
    const second = block.items[1]!;
    if (second.kind !== "multi") throw new Error("ожидался множественный выбор");
    for (const option of second.options.filter((o) => o.correct)) clickText(option.label.ru);
    clickText("Ответить");
    clickText("Дальше");

    // Раз читатель споткнулся, блок обязан подкинуть ещё одно такое же.
    expect(screen.getByText(block.spare!.prompt.ru)).toBeTruthy();
  });

  it("числовой ответ принимает и настоящий минус, и дефис", () => {
    render(<QuizBoard locale="ru" options={{ id: "adres" }} />);
    // Первое задание блока — поиск вранья в записке.
    const spot = blockById("adres")!.items[0]!;
    if (spot.kind !== "spot") throw new Error("ожидался поиск");
    clickText(spot.claims.find((c) => c.bad)!.text.ru);
    clickText("Дальше");

    const fields = screen.getAllByRole("textbox");
    fireEvent.change(fields[0]!, { target: { value: "5" } });
    fireEvent.change(fields[1]!, { target: { value: "−6" } });
    clickText("Ответить");
    expect(screen.getByText(/Пять вправо и шесть вниз/)).toBeTruthy();
  });

  it("несуществующий блок не роняет статью", () => {
    const { container } = render(<QuizBoard locale="ru" options={{ id: "нет-такого" }} />);
    expect(container.firstChild).toBeNull();
  });
});

describe("скорость", () => {
  it("за пределом студии блок объявляет рябь, а внутри — полёт", () => {
    render(<SpeedBoard locale="ru" />);
    expect(screen.getByText(/это полёт/)).toBeTruthy();

    const plus = screen.getByLabelText("по горизонтали +1") as HTMLButtonElement;
    for (let i = 0; i < 20 && !plus.disabled; i += 1) fireEvent.click(plus);
    expect(screen.getByText(/рябь/)).toBeTruthy();
  });

  it("предел назван читателю числом, а не на словах", () => {
    render(<SpeedBoard locale="ru" />);
    expect(screen.getByText(`${SPEED_LIMIT} клеток`)).toBeTruthy();
  });
});

describe("ключевые кадры", () => {
  it("смещение показано вычитанием, а не готовым числом", () => {
    render(<KeysBoard locale="ru" />);
    const line = screen.getByText("Смещение между кадрами").parentElement?.textContent ?? "";
    expect(line).toContain("−");
    expect(line).toContain("=");
  });

  it("сдвиг обоих кадров сохраняет смещение", () => {
    render(<KeysBoard locale="ru" />);
    const before = screen.getByText("Смещение между кадрами").parentElement?.textContent ?? "";
    clickText("Сдвинуть оба кадра разом");
    const after = screen.getByText("Смещение между кадрами").parentElement?.textContent ?? "";
    // Слагаемые изменились, результат — нет.
    expect(after).not.toBe(before);
    expect(after.split("=")[1]).toBe(before.split("=")[1]);
  });
});

describe("три вида", () => {
  it("первая цель названа числами и ждёт сборки", () => {
    render(<ViewsBoard locale="ru" />);
    expect(screen.getByText("Собрать вектор")).toBeTruthy();
    expect(screen.getByText("(0, 0, 0)")).toBeTruthy();
  });

  it("все три вида подписаны своими парами осей", () => {
    render(<ViewsBoard locale="ru" />);
    for (const name of ["Вид сверху", "Вид спереди", "Вид сбоку"]) {
      expect(screen.getByText(name)).toBeTruthy();
    }
  });
});

describe("сдача", () => {
  it("показывает лист и первое задание финала", () => {
    render(<FinalBoard locale="ru" />);
    expect(screen.getByLabelText(/Монтажный лист/)).toBeTruthy();
    expect(screen.getByText(/Снимите смещение/)).toBeTruthy();
  });

  it("длина считается по тому же смещению, что снято на первом шаге", () => {
    render(<FinalBoard locale="ru" />);
    const fields = screen.getAllByRole("textbox");
    fireEvent.change(fields[0]!, { target: { value: "8" } });
    fireEvent.change(fields[1]!, { target: { value: "-6" } });
    clickText("Ответить");
    clickText("Дальше");
    fireEvent.change(screen.getAllByRole("textbox")[0]!, { target: { value: String(norm({ x: 8, y: -6 })) } });
    clickText("Ответить");
    expect(screen.getByText(/Предел студии — девять/)).toBeTruthy();
  });
});

describe("оба языка", () => {
  it("английская локаль не оставляет русских подписей в панели", () => {
    const { container } = render(<TakeBoard locale="en" />);
    expect(within(container).getByText("how far")).toBeTruthy();
    expect(within(container).queryByText("насколько")).toBeNull();
  });
});
