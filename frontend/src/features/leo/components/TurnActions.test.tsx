import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { LeoTurn } from "@/features/leo/lib/leo-state";

import { TurnActions } from "./TurnActions";

/**
 * Копирование подтверждается галочкой.
 *
 * Буфер обмена невидим: без отклика читатель не знает, сработало ли нажатие,
 * и жмёт второй раз. Проверяется и обратное — что галочка не залипает: она
 * держится полторы секунды и уходит, иначе следующее копирование выглядело бы
 * уже сделанным.
 */

const labels = {
  copy: "Скопировать",
  copied: "Скопировано",
  edit: "Изменить",
  retry: "Переспросить",
};

const turn: LeoTurn = {
  id: "t1",
  blocks: [{ type: "text", role: "assistant", text: "Ответ." }],
};

function mount() {
  render(
    <TurnActions
      turn={turn}
      isUser={false}
      isRetrying={false}
      labels={labels}
      onEdit={() => {}}
      onRetry={() => {}}
    />,
  );
}

describe("TurnActions", () => {
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("показывает галочку и кладёт реплику в буфер", async () => {
    const user = userEvent.setup();
    mount();

    await user.click(screen.getByRole("button", { name: labels.copy }));

    expect(await screen.findByRole("button", { name: labels.copied })).toBeDefined();
    await expect(navigator.clipboard.readText()).resolves.toBe("Ответ.");
  });

  it("снимает подтверждение, а не оставляет его навсегда", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount();

    await user.click(screen.getByRole("button", { name: labels.copy }));
    expect(await screen.findByRole("button", { name: labels.copied })).toBeDefined();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1600);
    });

    expect(screen.getByRole("button", { name: labels.copy })).toBeDefined();
  });
});
