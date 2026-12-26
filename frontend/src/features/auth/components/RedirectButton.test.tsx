import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RedirectButton } from "./RedirectButton";

/**
 * Запасная кнопка на телефоне: когда фирменная кнопка VK ID не встала, на её
 * месте — такой же квадрат провайдера, а не маленький знак в рамке.
 */

afterEach(cleanup);

function show(variant: "wide" | "icon") {
  render(
    <RedirectButton
      provider="vk"
      label="Войти через VK ID"
      next="/blog/x"
      variant={variant}
      onError={() => {}}
      fallbackMessage="—"
    />,
  );
  return screen.getByRole("button", { name: "Войти через VK ID" });
}

describe("запасная кнопка входа", () => {
  it("на телефоне — квадрат VK во всю кнопку, подпись в aria-label", () => {
    const button = show("icon");
    expect(button.className).toContain("size-11");
    expect(button.className).not.toContain("border");
    expect(button.querySelector("rect")?.getAttribute("fill")).toBe("#0077FF");
    expect(button.textContent).toBe("");
  });

  it("на компьютере — кнопка с подписью и знаком", () => {
    const button = show("wide");
    expect(button.textContent).toBe("Войти через VK ID");
    expect(button.className).toContain("border");
  });
});
