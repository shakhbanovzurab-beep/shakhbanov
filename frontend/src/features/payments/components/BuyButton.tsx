"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useRef, useState, useTransition } from "react";

import { useViewer } from "@/features/auth/hooks/useViewer";
import { CheckoutError, newAttemptKey, startPurchase } from "@/features/payments/api/client";
import { useOwned } from "@/features/payments/components/OwnedProvider";
import { fill, formatRub } from "@/features/payments/lib/money";
import { goToBank } from "@/features/payments/lib/redirect";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath, loginPath } from "@/shared/lib/locale-path";

const PRIMARY =
  "lift flex w-full items-center justify-center rounded-full bg-[var(--color-accent)] px-7 py-4 text-[17px] font-bold text-[var(--color-on-accent)] tabular-nums disabled:opacity-50";
const SECONDARY =
  "lift flex w-full items-center justify-center rounded-full border border-[var(--color-divider)] px-7 py-4 text-[16px] font-bold hover:bg-[var(--color-bg)]";

type BuyButtonProps = { productId: string; price: number; postSlug: string; locale: Locale };

/**
 * Кнопка «Купить» в карточке материала.
 *
 * Цена видна всем — гостю тоже (требование банка: цену товара видит любой
 * посетитель). Гостю та же кнопка «Купить за … ₽» ведёт ко входу и обратно
 * на статью: купленное живёт в кабинете, и без аккаунта его негде хранить.
 * Купивший видит путь к файлу, а не вторую покупку — сервер её отклонил бы.
 */
export function BuyButton({ productId, price, postSlug, locale }: BuyButtonProps) {
  const t = getDictionary(locale);
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading } = useViewer();
  const owned = useOwned();
  // Ключ повтора заводится на первую отправку попытки и живёт до отказа.
  const attempt = useRef("");
  const [error, setError] = useState("");
  const [isPending, startTransition] = useTransition();
  const label = fill(t.productBuy, { price: formatRub(price, locale) });

  if (!loading && !user) {
    return (
      <div className="flex w-full flex-col items-stretch gap-2">
        <Link href={loginPath(pathname, locale)} className={PRIMARY}>
          {label}
        </Link>
        <div className="text-center text-[13px] opacity-70">{t.productLogin}</div>
      </div>
    );
  }
  if (owned.ids.has(productId)) {
    return (
      <Link href={`${localizedPath("/account", locale)}?tab=purchases`} className={SECONDARY}>
        {t.productOwned} · {t.payDownload}
      </Link>
    );
  }

  const buy = () => {
    setError("");
    attempt.current ||= newAttemptKey();
    startTransition(async () => {
      try {
        const out = await startPurchase({ product_id: productId, post_slug: postSlug }, attempt.current);
        goToBank(out, router.push);
      } catch (failure) {
        attempt.current = "";
        const known = failure instanceof CheckoutError && failure.status !== 502;
        setError(known ? failure.message : t.paymentStartFailed);
      }
    });
  };

  return (
    <div className="flex w-full flex-col items-stretch gap-2">
      <button
        type="button"
        onClick={buy}
        disabled={loading || !owned.ready || isPending}
        aria-busy={isPending}
        className={PRIMARY}
      >
        {isPending ? t.supportRedirecting : label}
      </button>
      <div aria-live="polite" className="text-[13px] text-[var(--color-accent-700)]">
        {error}
      </div>
    </div>
  );
}
