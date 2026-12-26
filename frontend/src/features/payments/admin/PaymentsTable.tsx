import Link from "next/link";

import { KIND_LABEL, STATUS_LABEL, STATUS_STYLE } from "@/features/payments/admin/labels";
import type { PaymentRow } from "@/features/payments/admin/queries";
import { formatRub } from "@/features/payments/lib/money";
import { formatDate } from "@/shared/lib/format";

/** Таблица журнала платежей; строка ведёт на страницу платежа. */
export function PaymentsTable({ items, base }: { items: PaymentRow[]; base: string }) {
  if (items.length === 0) {
    return <p className="mt-6 text-center text-[16px] opacity-70">Платежей с такими условиями нет</p>;
  }
  return (
    <div className="overflow-x-auto rounded-2xl border border-[var(--color-divider)]">
      <table className="w-full min-w-[760px] text-[15px]">
        <thead>
          <tr className="bg-[var(--color-surface)] text-[12px] tracking-[0.1em] uppercase opacity-70">
            <th className="px-5 py-3 text-left font-bold">Платёж</th>
            <th className="px-5 py-3 text-left font-bold">Плательщик</th>
            <th className="px-5 py-3 text-left font-bold">Состояние</th>
            <th className="px-5 py-3 text-right font-bold">Сумма</th>
            <th className="px-5 py-3 text-right font-bold">Дата</th>
          </tr>
        </thead>
        <tbody>
          {items.map((row) => (
            <tr key={row.id} className="border-t border-[var(--color-divider)]">
              <td className="px-5 py-3">
                <Link href={`${base}/payments/${row.id}`} className="font-bold hover:opacity-70">
                  {KIND_LABEL[row.kind]}
                </Link>
                <p className="m-0 text-[13px] opacity-64">{row.description}</p>
              </td>
              <td className="px-5 py-3 text-[14px] break-all opacity-80">{row.email ?? "—"}</td>
              <td className="px-5 py-3">
                <span className={`rounded-full px-2.5 py-1 text-[12px] font-bold ${STATUS_STYLE[row.status] ?? ""}`}>
                  {STATUS_LABEL[row.status]}
                </span>
                {row.error_code ? (
                  <p className="m-0 mt-1 font-mono text-[12px] opacity-55">код {row.error_code}</p>
                ) : null}
              </td>
              <td className="px-5 py-3 text-right font-mono text-[14px] tabular-nums">
                {formatRub(row.amount, "ru")} ₽
                {row.refunded_amount > 0 ? (
                  <p className="m-0 text-[12px] opacity-64">−{formatRub(row.refunded_amount, "ru")} ₽</p>
                ) : null}
              </td>
              <td className="px-5 py-3 text-right font-mono text-[13px] opacity-70">
                {formatDate(row.created_at, "ru") || "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
