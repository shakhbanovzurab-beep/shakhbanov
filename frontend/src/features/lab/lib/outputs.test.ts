import { describe, expect, it } from "vitest";

import { merged } from "./outputs";
import type { LabOutput } from "../types";

const out = (name: "stdout" | "stderr", text: string): LabOutput => ({
  type: "stream",
  name,
  text,
});

describe("склейка вывода", () => {
  it("соседние куски одного потока становятся одним блоком", () => {
    expect(merged([out("stdout", "раз"), out("stdout", "два")])).toEqual([
      out("stdout", "раздва"),
    ]);
  });

  it("полоса прогресса собирается, хотя её разрывает печать", () => {
    // Так выглядит `for i in tqdm(...): print(i)`: полоса идёт в поток
    // ошибок, числа — в поток вывода. Пока склеивались только соседи, от
    // полосы оставались два обломка — замерший «0%» и «100%».
    const folded = merged([
      out("stderr", "\r 0%|          | 0/2"),
      out("stdout", "0\n"),
      out("stderr", "\r 50%|#####     | 1/2"),
      out("stdout", "1\n"),
      out("stderr", "\r100%|##########| 2/2"),
    ]);

    expect(folded).toEqual([
      out("stderr", "\r 0%|          | 0/2\r 50%|#####     | 1/2\r100%|##########| 2/2"),
      out("stdout", "0\n1\n"),
    ]);
  });

  it("печать до вопроса и после ответа остаётся одним блоком", () => {
    // Ответив, читатель убирает поле ввода, и на его месте ничего не
    // остаётся: разрывать печать пустотой незачем.
    const ask: LabOutput = { type: "input", prompt: "имя: " };
    const folded = merged([out("stdout", "здравствуйте\n"), ask, out("stdout", "Зураб\n")]);

    expect(folded).toEqual([out("stdout", "здравствуйте\nЗураб\n"), ask]);
  });

  it("печать не перепрыгивает через таблицу", () => {
    // Таблица появилась в выводе в свой момент: печать, склеенная через неё,
    // встала бы раньше того, что её породило.
    const table: LabOutput = {
      type: "table",
      columns: [{ name: "a", type: "int" }],
      rows: [[1]],
      total_rows: 1,
      truncated: false,
      note: null,
    };
    const folded = merged([out("stdout", "до\n"), table, out("stdout", "после\n")]);

    expect(folded).toEqual([out("stdout", "до\n"), table, out("stdout", "после\n")]);
  });
});
