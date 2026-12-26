import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PaymentResult } from "./PaymentResult";

/**
 * Страница результата верит серверу, а не адресу возврата: итог приходит
 * только из `/payments/{id}`, и пока его нет, страница спрашивает снова.
 */

const PAID = {
  id: "p1",
  kind: "purchase",
  status: "paid",
  amount: 49_000,
  created_at: "2026-10-12T10:00:00Z",
  product: { id: "x", slug: "linreg-code", title: "Код" },
  purchase_id: "u1",
};

function serve(...answers: { status: number; body: unknown }[]) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      const answer = answers[Math.min(calls.length - 1, answers.length - 1)];
      return new Response(JSON.stringify(answer.body), { status: answer.status });
    }),
  );
  return calls;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("итог оплаты", () => {
  it("оплаченная покупка даёт скачать файл и ведёт в покупки", async () => {
    serve({ status: 200, body: PAID });
    render(<PaymentResult paymentId="p1" locale="ru" />);
    expect(await screen.findByText("Оплата прошла")).toBeTruthy();
    const download = screen.getByRole("link", { name: "Скачать" });
    expect(download.getAttribute("href")).toBe("/api/v1/payments/me/purchases/u1/download");
    expect(screen.getByRole("link", { name: "Мои покупки" }).getAttribute("href")).toBe("/account?tab=purchases");
  });

  it("неизвестный платёж — честное «нет такого», без опроса дальше", async () => {
    const calls = serve({ status: 404, body: { error: { code: "not_found", message: "нет" } } });
    render(<PaymentResult paymentId="nope" locale="ru" />);
    expect(await screen.findByText(/Такого платежа нет/)).toBeTruthy();
    expect(calls).toHaveLength(1);
  });

  it("ожидание опрашивается снова, пока банк не ответит итогом", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = serve(
      { status: 200, body: { ...PAID, kind: "donation", status: "pending", purchase_id: null } },
      { status: 200, body: { ...PAID, kind: "donation", status: "rejected", purchase_id: null } },
    );
    render(<PaymentResult paymentId="p1" locale="ru" />);
    expect(await screen.findByText("Ждём подтверждения банка")).toBeTruthy();
    await vi.advanceTimersByTimeAsync(1600);
    await waitFor(() => expect(screen.getByText("Оплата не прошла")).toBeTruthy());
    expect(screen.getByRole("link", { name: "Попробовать ещё раз" }).getAttribute("href")).toBe("/support");
    expect(calls).toHaveLength(2);
  });
});
