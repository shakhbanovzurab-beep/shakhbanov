import Link from "next/link";

import { siteTrackers } from "@/features/legal/lib/tracker-config";
import { AdSlot } from "@/features/posts/components/AdSlot";
import type { Locale, PostCard } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

type ArticleAsideProps = {
  /** Статья, рядом с которой колонка: по ней блок рекламы получает свой показ. */
  postId: string;
  links: PostCard[];
  locale: Locale;
};

/**
 * Правая колонка статьи: три материала «по теме» и блок РСЯ. Номер блока —
 * из окружения на каждый запрос: пустой `RSYA_BLOCK_ID` — рекламы нет.
 */
export function ArticleAside({ postId, links, locale }: ArticleAsideProps) {
  const t = getDictionary(locale);
  const adBlock = siteTrackers().rsya;
  const path = (href: string) => localizedPath(href, locale);
  return (
    <aside className="sticky top-[var(--sticky-aside-top)] flex max-h-[calc(100vh-var(--sticky-aside-top)-20px)] transition-[top] duration-300 ease-[cubic-bezier(.2,.7,.3,1)] flex-col gap-2.5 self-stretch overflow-auto @max-[900px]/app:hidden">
      {links.length > 0 ? (
        <>
          <p className="mb-1.5 text-[11px] tracking-[0.18em] uppercase opacity-60">
            {t.recsTitle}
          </p>
          {links.slice(0, 3).map((item) => (
            <Link
              key={item.id}
              href={path(postPath(item))}
              className="lift rounded-[20px] bg-[var(--color-surface)] p-4 text-[15px] leading-[1.35] font-semibold hover:shadow-[var(--shadow-md)]"
            >
              {item.title}
              <span className="mt-2 block text-[12px] font-normal opacity-64">
                {formatReadingTime(item.reading_time_minutes, locale)}
              </span>
            </Link>
          ))}
        </>
      ) : null}
      {adBlock === undefined ? null : <AdSlot key={postId} blockId={adBlock} />}
    </aside>
  );
}
