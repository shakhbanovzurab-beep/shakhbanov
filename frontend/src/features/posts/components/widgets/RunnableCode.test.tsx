import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RunnableCode } from "./RunnableCode";

/**
 * Блок кода статьи с кнопкой запуска.
 *
 * Вёрстку и поведение проверять здесь незачем — их даёт `CodeBlockView`, тот
 * же, что рисует блоки кода Leo. Проверяется стык: параметры из разметки
 * доезжают до блока, подсветка переживает разбор, а нажатие уходит в ту же
 * песочницу с тем кодом, который читатель видит.
 */

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const CODE = 'print("Accuracy: 0.750")';

const TOKENS = [
  [
    ["nb", "print"],
    ["p", "("],
    ["s2", '"Accuracy: 0.750"'],
    ["p", ")"],
  ],
];

function answers(body: unknown, ok = true) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok,
    json: () => Promise.resolve(body),
  } as Response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("блок кода с запуском", () => {
  it("приезжает свёрнутым: видна шапка, кода нет", () => {
    render(<RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);

    expect(screen.getByText("python")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Запустить" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Копировать код" })).toBeTruthy();
    // Два десятка развёрнутых блоков подряд превращают статью в простыню кода.
    expect(screen.queryByText(CODE)).toBeNull();
  });

  it("говорит в шапке, сколько строк скрыто", () => {
    const code = "import math\n\ndef precision(tp, fp):\n    return tp / (tp + fp)\n";
    render(<RunnableCode locale="ru" options={{ lang: "python", code, tokens: null }} />);

    // Хвостовой перевод строки ограды не считается: строк ровно четыре.
    expect(screen.getByText("скрыто строк: 4")).toBeTruthy();
  });

  it("разворачивается по кнопке", () => {
    render(<RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);

    fireEvent.click(screen.getByRole("button", { name: "Развернуть код" }));
    expect(screen.getByText("print")).toBeTruthy();
    expect(screen.getByText('"Accuracy: 0.750"')).toBeTruthy();
  });

  it("отправляет в песочницу тот код, который показан", async () => {
    const fetchMock = answers({ status: "ok", stdout: "", elapsed_ms: 1, artifacts: [] });
    render(<RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);

    fireEvent.click(screen.getByRole("button", { name: "Запустить" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    // Та же песочница, что у витрины лаборатории и у чата.
    expect(url).toBe("/api/v1/leo/run");
    expect(JSON.parse(String(init.body))).toEqual({ lang: "python", code: CODE });
  });

  it("показывает вывод под кодом и заодно разворачивает блок", async () => {
    answers({ status: "ok", stdout: "Accuracy: 0.750", elapsed_ms: 12, artifacts: [] });
    render(<RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);

    fireEvent.click(screen.getByRole("button", { name: "Запустить" }));
    // Нажали запуск — значит хотят видеть, что именно выполняется.
    await waitFor(() => expect(screen.getByText("print")).toBeTruthy());
    // «Accuracy: 0.750» есть и в самом коде, поэтому вывод ищется по точному
    // совпадению текста узла: в коде эта строка живёт внутри кавычек.
    await waitFor(() => expect(screen.getByText("Accuracy: 0.750")).toBeTruthy());
    // Отметки времени в статье нет: блок считается мгновенно, и «выполнено за
    // 0.00 с» под каждым из двух десятков блоков — только шум.
    expect(screen.queryByText(/выполнено за/)).toBeNull();
  });

  it("пока считает, пишет «Выполняется…», а не подпись кнопки", async () => {
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));
    render(<RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);

    fireEvent.click(screen.getByRole("button", { name: "Запустить" }));

    // «Запустить…» под кодом читалось как приглашение, а не как ход работы.
    expect((await screen.findByRole("status")).textContent).toBe("Выполняется…");
  });

  it("рисует график из matplotlib картинкой под выводом", async () => {
    answers({
      status: "ok",
      stdout: "",
      elapsed_ms: 40,
      artifacts: [{ type: "image", mime: "image/png", data: "iVBORw0KGgo=" }],
    });
    render(<RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);

    fireEvent.click(screen.getByRole("button", { name: "Запустить" }));

    const plot = await screen.findByRole("img", { name: "График, построенный кодом" });
    expect(plot.getAttribute("src")).toBe("data:image/png;base64,iVBORw0KGgo=");
  });

  it("не падает на испорченных токенах — просто рисует код без подсветки", () => {
    render(
      <RunnableCode locale="ru" options={{ lang: "python", code: CODE, tokens: [["k"]] }} />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Развернуть код" }));
    expect(screen.getByText(CODE)).toBeTruthy();
  });

  it("ничего не рисует без кода", () => {
    const { container } = render(<RunnableCode locale="ru" options={{ lang: "python" }} />);
    expect(container.textContent).toBe("");
  });

  it("берёт подписи по языку читателя", () => {
    render(<RunnableCode locale="en" options={{ lang: "python", code: CODE, tokens: TOKENS }} />);
    expect(screen.getByRole("button", { name: "Run" })).toBeTruthy();
  });
});
