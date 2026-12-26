import type { Metadata } from "next";

import { fetchPaymentsConfig } from "@/features/payments/api/queries";
import { DonationForm } from "@/features/payments/components/DonationForm";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";
import { absoluteUrl } from "@/shared/lib/seo";

/**
 * Прежний способ поддержки — внешняя страница CloudTips. Остаётся запасным,
 * пока приём платежей Т-Банка не включён (`PAYMENTS_ENABLED`): ссылка
 * «Поддержать проект» в подвале не должна вести в тупик. Убрать вместе с
 * этим блоком, когда терминал заработает в бою.
 */
const FALLBACK_URL = "https://pay.cloudtips.ru/p/9589ace3";

/**
 * Форма интерактивная, а значит маршрут обязан быть динамическим: без
 * этого страница пререндерится без nonce, CSP режет её скрипты, и кнопка
 * оплаты молча не работает (см. `[trustSlug]/page.tsx`).
 */
export const dynamic = "force-dynamic";

/**
 * Страница служебная, а не поисковая: под неё нет запроса, на который она
 * отвечала бы лучше статьи. Поэтому `noindex, follow` и вне карты сайта —
 * гейт замыкания обхода (G-07) такие адреса допускает. Ссылки с неё
 * краулер проходит как обычно.
 */
export async function generateMetadata(): Promise<Metadata> {
  const locale = await resolveLocale();
  const t = getDictionary(locale);
  return {
    title: t.supportProject,
    description: t.supportLead,
    alternates: { canonical: absoluteUrl("/support", locale) },
    robots: { index: false, follow: true },
  };
}

export default async function SupportPage() {
  const [locale, config] = await Promise.all([resolveLocale(), fetchPaymentsConfig()]);
  const t = getDictionary(locale);

  return (
    // Не `main`: макет уже завёл его вокруг содержимого страницы.
    <div className="mx-auto max-w-[760px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <p className="mb-4 text-[12px] tracking-[0.2em] uppercase opacity-64">{t.supportEyebrow}</p>
      <h1 className="m-0 mb-4 text-[clamp(30px,6cqw,46px)] leading-[1.06] tracking-[-0.035em]">
        {t.supportProject}
      </h1>
      <p className="m-0 mb-9 max-w-[56ch] text-[18px] leading-[1.6] opacity-74">{t.supportLead}</p>

      {config?.enabled ? (
        <div className="rounded-[32px] border border-[var(--color-divider)] bg-[var(--color-surface)] p-[34px] shadow-[0_24px_60px_-32px_rgb(0_0_0/0.28)] @max-[760px]/app:p-5">
          <DonationForm locale={locale} config={config} />
        </div>
      ) : (
        <div
          role="status"
          className="rounded-[26px] border border-dashed border-[var(--color-divider)] px-7 py-8 text-[16px] leading-[1.6]"
        >
          <p className="m-0 mb-5">{t.supportDisabled}</p>
          {/* Чужой домен: `noopener` обязателен, иначе вкладка получит ссылку на наше окно. */}
          <a
            href={FALLBACK_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="lift inline-flex rounded-full bg-[var(--color-accent)] px-7 py-3 text-[15px] font-bold text-[var(--color-on-accent)]"
          >
            {t.supportFallback}
          </a>
        </div>
      )}
    </div>
  );
}
