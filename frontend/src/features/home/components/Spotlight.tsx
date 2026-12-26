import Link from "next/link";

import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate, formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/** Раздел в фокусе: вводный текст слева и список материалов справа. */
export function Spotlight({ posts, locale }: { posts: PostCardData[]; locale: Locale }) {
  const t = getDictionary(locale);
  return (
    <section className="grid items-start gap-14 border-t border-[var(--color-divider)] py-14 @min-[900px]/app:grid-cols-[1fr_1.25fr]">
      <div>
        <p className="mb-4 text-[12px] tracking-[0.2em] uppercase opacity-64">
          {t.spotlightKicker}
        </p>
        <h2 className="m-0 mb-4 font-[family-name:var(--font-heading)] text-[40px] leading-[1.04] tracking-[-0.035em] @max-[900px]/app:text-[clamp(28px,8cqw,40px)]">
          {t.lab}
        </h2>
        <p className="mb-[22px] max-w-[34ch] text-[17px] leading-[1.6] opacity-78">
          {t.spotlightLead}
        </p>
        <Link
          href={localizedPath("/blog", locale)}
          className="lift inline-flex rounded-full border border-[var(--color-divider)] px-6 py-3 text-[15px] font-bold hover:bg-[var(--color-surface)]"
        >
          {t.allInSection} →
        </Link>
      </div>
      <div className="flex flex-col">
        {posts.map((post) => (
          <Link
            key={post.id}
            href={localizedPath(postPath(post), locale)}
            className="lift grid grid-cols-[1fr_auto] items-center gap-6 rounded-[18px] border-t border-[var(--color-divider)] px-4 py-[22px] hover:bg-[var(--color-surface)] hover:pl-[26px]"
          >
            <span>
              <span className="block text-[21px] leading-[1.25] font-bold tracking-[-0.018em]">
                {post.title}
              </span>
              <span className="mt-1.5 block text-[15px] leading-[1.5] opacity-74">
                {post.lead}
              </span>
            </span>
            <span className="text-right text-[13px] whitespace-nowrap opacity-60">
              {formatDate(post.published_at, locale)}
              <br />
              {formatReadingTime(post.reading_time_minutes, locale)}
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}
