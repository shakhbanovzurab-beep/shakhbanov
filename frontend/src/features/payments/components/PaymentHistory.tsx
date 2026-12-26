import { PAYMENT_DATE, formatRub } from "@/features/payments/lib/money";
import type { HistoryItem } from "@/features/payments/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/**
 * История платежей читателя: пожертвования и покупки вместе, но с явной
 * подписью вида — это разные вещи, и строка не должна их смешивать.
 */
export function PaymentHistory({ items, locale }: { items: HistoryItem[]; locale: Locale }) {
  const t = getDictionary(locale);
  const date = PAYMENT_DATE[locale];

  return (
    <section aria-labelledby="history-title">
      <h2 id="history-title" className="m-0 mb-5 text-[24px] tracking-[-0.02em]">
        {t.historyTitle}
      </h2>
      <ul className="m-0 list-none divide-y divide-[var(--color-divider)] rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-0">
        {items.map((item) => (
          <li key={item.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-5 py-4">
            <span className="min-w-0 flex-1 text-[15px]">
              <span className="font-bold">
                {item.kind === "donation" ? t.historyDonation : t.historyPurchase}
              </span>
              <span className="opacity-70"> · {item.description}</span>
            </span>
            <span className="text-[13px] opacity-64">
              <time dateTime={item.created_at}>{date.format(new Date(item.created_at))}</time>
            </span>
            <span className="text-[13px] opacity-80">{t[`status_${item.status}`]}</span>
            <span className="text-[15px] font-bold tabular-nums">{formatRub(item.amount, locale)} ₽</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
