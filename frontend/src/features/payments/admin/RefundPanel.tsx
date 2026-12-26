"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { explainFailure } from "@/features/admin/lib/project-draft";
import { FIELD, LABEL } from "@/features/admin/lib/project-fields";
import { kopecksOf } from "@/features/payments/admin/product-draft";
import { formatRub } from "@/features/payments/lib/money";

const BUTTON =
  "rounded-[10px] border border-[var(--color-divider)] px-3 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)] disabled:opacity-50";

type RefundPanelProps = { paymentId: string; refundable: number; canRefund: boolean };

/**
 * Возврат и сверка платежа.
 *
 * Возврат — в два нажатия: деньги уходят из банка сразу и обратно не
 * приходят. Пустая сумма — весь остаток; полный возврат покупки закрывает
 * доступ к материалу, частичный — нет.
 */
export function RefundPanel({ paymentId, refundable, canRefund }: RefundPanelProps) {
  const router = useRouter();
  const [amount, setAmount] = useState("");
  const [armed, setArmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();
  const api = `/api/v1/admin/shop/payments/${paymentId}`;

  const send = (path: string, body: unknown) => {
    setError(null);
    startTransition(async () => {
      const response = await fetch(`${api}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      setArmed(false);
      if (!response.ok) {
        setError(await explainFailure(response));
        return;
      }
      setAmount("");
      router.refresh();
    });
  };

  const refund = () => {
    const value = amount.trim() ? kopecksOf(amount) : null;
    if (amount.trim() && value === null) {
      setError("Сумма возврата — число рублей, например 150 или 150,50");
      return;
    }
    if (!armed) {
      setArmed(true);
      return;
    }
    send("/refund", { amount: value });
  };

  return (
    <section aria-label="Действия" className="mb-8 rounded-2xl border border-[var(--color-divider)] p-5">
      <div className="flex flex-wrap items-end gap-3">
        <button type="button" onClick={() => send("/sync", {})} disabled={isPending} className={BUTTON}>
          Сверить с банком
        </button>
        {canRefund ? (
          <>
            <div>
              <label htmlFor="refund-amount" className={LABEL}>
                Вернуть, ₽ (пусто — весь остаток {formatRub(refundable, "ru")} ₽)
              </label>
              <input
                id="refund-amount"
                inputMode="decimal"
                value={amount}
                onChange={(event) => {
                  setAmount(event.target.value);
                  setArmed(false);
                }}
                className={`${FIELD} w-[220px] tabular-nums`}
              />
            </div>
            <button
              type="button"
              onClick={refund}
              disabled={isPending}
              className={`${BUTTON} ${armed ? "text-[var(--color-danger)]" : ""}`}
            >
              {armed ? "Точно вернуть деньги" : "Вернуть деньги"}
            </button>
          </>
        ) : null}
      </div>
      <p aria-live="polite" className="m-0 mt-3 text-[14px] text-[var(--color-danger)]">
        {error ?? ""}
      </p>
    </section>
  );
}
