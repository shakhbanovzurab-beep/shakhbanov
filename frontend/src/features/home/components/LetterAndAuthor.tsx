import Link from "next/link";

import { profileName } from "@/features/about/lib/profile";
import { SubscribeForm } from "@/features/newsletter/components/SubscribeForm";
import type { Locale, Page, PostCard as PostCardData, SeriesRead } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { captchaSiteKey } from "@/shared/lib/captcha";
import { formatNumber } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { Avatar } from "@/shared/ui/Avatar";

/** Письмо и автор внизу главной: подписка слева, карточка автора с цифрами справа. */
export function LetterAndAuthor({
  feed,
  series,
  locale,
}: {
  feed: Page<PostCardData>;
  series: SeriesRead[];
  locale: Locale;
}) {
  const t = getDictionary(locale);
  return (
    <section className="mt-20 grid overflow-hidden rounded-[36px] bg-[var(--color-surface)] @min-[900px]/app:grid-cols-[1.15fr_0.85fr]">
      <SubscribeForm
        locale={locale}
        captchaSiteKey={captchaSiteKey()}
        labels={{
          kicker: t.letterKicker,
          title: t.letterTitle,
          lead: t.letterLead,
          note: t.letterNote,
          action: t.subscribe,
        }}
      />
      <div className="flex flex-col justify-center gap-[22px] border-l border-[var(--color-divider)] px-12 py-[52px] @max-[760px]/app:px-5 @max-[760px]/app:py-7">
        <div className="flex items-center gap-4">
          <Avatar
            name={profileName(locale)}
            size={64}
            tone="bg-[var(--color-bg)] text-[var(--color-text)]"
          />
          <div>
            <p className="font-[family-name:var(--font-heading)] text-[20px] tracking-[-0.02em]">{profileName(locale)}</p>
            <Link
              href={localizedPath("/about-me", locale)}
              className="text-[14px] font-bold text-[var(--color-accent-700)]"
            >
              {t.aboutMe} →
            </Link>
          </div>
        </div>
        <p className="m-0 text-[16px] leading-[1.6] opacity-80">{t.authorBlurb}</p>
        <div className="flex gap-[34px]">
          <Metric value={formatNumber(feed.total, locale)} label={t.materials} />
          <Metric
            value={formatNumber(
              feed.items.reduce((sum, post) => sum + post.stats.views, 0),
              locale,
            )}
            label={t.views}
          />
          <Metric value={String(series.length)} label={t.seriesWord} />
        </div>
      </div>
    </section>
  );
}

/** Метрика в карточке автора: крупное число заголовочным шрифтом и подпись. */
function Metric({ value, label }: { value: string; label: string }) {
  return (
    <div>
      <div className="font-[family-name:var(--font-heading)] text-[28px] leading-none">{value}</div>
      <div className="text-[12px] tracking-[0.08em] uppercase opacity-64">{label}</div>
    </div>
  );
}
