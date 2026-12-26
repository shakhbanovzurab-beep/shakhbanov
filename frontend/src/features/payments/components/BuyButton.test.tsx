import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  usePathname: () => "/blog/rfm-analiz",
  useRouter: () => ({ push: vi.fn() }),
}));

const { forgetViewer } = await import("@/features/auth/hooks/useViewer");
const { BuyButton } = await import("./BuyButton");
const { OwnedProvider } = await import("./OwnedProvider");

/**
 * Цену товара видит любой посетитель — гость тоже (требование банка).
 * Гостю кнопка с ценой ведёт ко входу и обратно на статью.
 */

function serve(me: { status: number; body: unknown }, owned: string[] = []) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.startsWith("/api/v1/me")) return new Response(JSON.stringify(me.body), { status: me.status });
      return new Response(JSON.stringify({ product_ids: owned }), { status: 200 });
    }),
  );
  forgetViewer();
}

function show() {
  render(
    <OwnedProvider ids={["p1"]}>
      <BuyButton productId="p1" price={49_000} postSlug="rfm-analiz" locale="ru" />
    </OwnedProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("кнопка покупки", () => {
  it("гость видит цену, а кнопка ведёт ко входу с возвратом на статью", async () => {
    serve({ status: 401, body: {} });
    show();
    const link = await screen.findByRole("link", { name: "Купить за 490 ₽" });
    expect(link.getAttribute("href")).toContain("/auth?next=");
    expect(link.getAttribute("href")).toContain(encodeURIComponent("/blog/rfm-analiz"));
    expect(screen.getByText("Покупка — после входа в аккаунт")).toBeTruthy();
  });

  it("вошедший видит ту же цену на кнопке оплаты", async () => {
    serve({ status: 200, body: { id: "u1", email: "a@b.c" } });
    show();
    const button = await screen.findByRole("button", { name: "Купить за 490 ₽" });
    expect(button.tagName).toBe("BUTTON");
  });
});
