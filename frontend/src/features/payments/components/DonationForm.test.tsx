import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { PaymentsConfig } from "@/features/payments/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const { DonationForm } = await import("./DonationForm");

/**
 * Форма пожертвования: сумма, ключ повтора, переход к банку и отказ.
 * Карта на сайте не вводится — форма лишь уводит на страницу банка.
 */

const CONFIG: PaymentsConfig = {
  enabled: true,
  demo: true,
  donation_min_rub: 50,
  donation_max_rub: 300_000,
  presets_rub: [300, 500, 1000, 3000],
  email_required: false,
};

const assign = vi.fn();
let requests: { url: string; init: RequestInit }[] = [];

function respond(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      requests.push({ url, init });
      return new Response(JSON.stringify(body), { status });
    }),
  );
}

beforeEach(() => {
  requests = [];
  vi.stubGlobal("location", { ...window.location, assign });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  assign.mockReset();
  push.mockReset();
});

describe("форма пожертвования", () => {
  it("по умолчанию выбрана вторая подсказка, своя сумма снимает выбор", () => {
    render(<DonationForm locale="ru" config={CONFIG} />);
    expect((screen.getByRole("radio", { name: "500 ₽" }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByRole("button", { name: "Поддержать на 500 ₽" }) as HTMLButtonElement).disabled).toBe(false);
    const custom = screen.getByLabelText("Другая сумма, ₽") as HTMLInputElement;
    fireEvent.change(custom, { target: { value: "4a9" } });
    expect(custom.value).toBe("49");
    expect((screen.getByRole("radio", { name: "500 ₽" }) as HTMLInputElement).checked).toBe(false);
    expect((screen.getByRole("button", { name: "Выберите сумму" }) as HTMLButtonElement).disabled).toBe(true);
    // Пометки тестового режима в боевом виде формы нет.
    expect(screen.queryByText(/Тестовый режим/)).toBeNull();
    expect(screen.getByText(/Безопасный платёж через Т-Банк/)).toBeTruthy();
  });

  it("уводит на страницу банка с суммой в рублях и ключом повтора", async () => {
    respond(201, { payment_id: "p1", status: "pending", payment_url: "https://pay.tbank.ru/new/1" });
    render(<DonationForm locale="ru" config={CONFIG} />);
    fireEvent.click(screen.getByRole("radio", { name: /^1\s000 ₽$/ }));
    fireEvent.click(screen.getByRole("button", { name: /^Поддержать на 1\s000 ₽$/ }));

    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://pay.tbank.ru/new/1"));
    const [{ url, init }] = requests;
    expect(url).toBe("/api/v1/payments/donations");
    expect(JSON.parse(String(init.body))).toEqual({ amount_rub: 1000, email: null, comment: null });
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toMatch(/^[0-9a-f]{32}$/);
  });

  it("отказ банка — сообщение и новый ключ на следующую попытку", async () => {
    respond(502, { error: { code: "payment_gateway", message: "Банк не принял" } });
    render(<DonationForm locale="ru" config={CONFIG} />);
    fireEvent.click(screen.getByRole("button", { name: "Поддержать на 500 ₽" }));
    expect(await screen.findByText(/Деньги не списаны/)).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Поддержать на 500 ₽" }));
    await waitFor(() => expect(requests).toHaveLength(2));
    const keys = requests.map(({ init }) => (init.headers as Record<string, string>)["Idempotency-Key"]);
    expect(keys[0]).not.toBe(keys[1]);
    expect(assign).not.toHaveBeenCalled();
  });

  it("закрытый уже платёж ведёт на страницу результата, а не наружу", async () => {
    respond(201, { payment_id: "p2", status: "paid", payment_url: null });
    render(<DonationForm locale="ru" config={CONFIG} />);
    fireEvent.click(screen.getByRole("button", { name: "Поддержать на 500 ₽" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/pay/p2"));
  });
});
