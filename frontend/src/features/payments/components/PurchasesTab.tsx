"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { downloadHref, fetchMyHistory, fetchMyPurchases } from "@/features/payments/api/client";
import { PaymentHistory } from "@/features/payments/components/PaymentHistory";
import { formatRub, formatSize } from "@/features/payments/lib/money";
import type { HistoryItem, PurchaseOut } from "@/features/payments/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { EmptyState, ErrorState, ListSkeleton } from "@/shared/ui/States";

type Loaded = { purchases: PurchaseOut[]; history: HistoryItem[] };
type State = { status: "loading" } | { status: "error" } | { status: "ready"; data: Loaded };

/**
 * Раздел кабинета «Покупки»: купленные материалы и история платежей.
 *
 * Скачивание — обычная ссылка на API: сервер проверяет право и отвечает
 * переходом на подписанную ссылку хранилища, живущую минуты. Поэтому
 * ссылка здесь не устаревает, в отличие от ссылки из письма.
 */
export function PurchasesTab({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const linkExpired = useSearchParams().get("link") === "expired";
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((value) => value + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([fetchMyPurchases(controller.signal), fetchMyHistory(controller.signal)])
      .then(([purchases, history]) => setState({ status: "ready", data: { purchases, history } }))
      .catch(() => {
        if (!controller.signal.aborted) setState({ status: "error" });
      });
    return () => controller.abort();
  }, [attempt]);

  if (state.status === "loading") return <ListSkeleton label={t.purchasesLoading} rows={2} />;
  if (state.status === "error") {
    return <ErrorState message={t.purchasesError} retryLabel={t.retry} onRetry={retry} />;
  }

  const { purchases, history } = state.data;
  return (
    <div className="flex flex-col gap-10">
      <section aria-labelledby="purchases-title">
        <h2 id="purchases-title" className="m-0 mb-5 text-[24px] tracking-[-0.02em]">
          {t.purchasesTitle}
        </h2>
        {linkExpired ? (
          <p role="status" className="mt-0 mb-4 text-[14px] text-[var(--color-accent-700)]">
            {t.purchasesLinkExpired}
          </p>
        ) : null}
        {purchases.length === 0 ? (
          <EmptyState title={t.purchasesEmpty} lead={t.purchasesEmptyLead} />
        ) : (
          <ul className="m-0 flex list-none flex-col gap-3 p-0">
            {purchases.map((purchase) => (
              <PurchaseRow key={purchase.id} purchase={purchase} locale={locale} />
            ))}
          </ul>
        )}
      </section>
      {history.length > 0 ? <PaymentHistory items={history} locale={locale} /> : null}
    </div>
  );
}

function PurchaseRow({ purchase, locale }: { purchase: PurchaseOut; locale: Locale }) {
  const t = getDictionary(locale);
  const { product } = purchase;
  const size = product.file_size ? formatSize(product.file_size, locale) : null;
  return (
    <li className="flex flex-wrap items-center gap-4 rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-5">
      <div className="min-w-0 flex-1">
        <p className="m-0 text-[16px] font-bold">{product.title}</p>
        <p className="m-0 mt-1 text-[13px] tabular-nums opacity-64">
          {formatRub(purchase.amount, locale)} ₽
          {size ? ` · ${size}` : ""}
        </p>
      </div>
      {purchase.revoked ? (
        <span className="text-[13px] font-bold opacity-70">{t.purchasesRevoked}</span>
      ) : (
        <a
          href={downloadHref(purchase.id)}
          className="lift inline-flex rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-[14px] font-bold text-[var(--color-on-accent)]"
        >
          {t.payDownload}
        </a>
      )}
    </li>
  );
}
