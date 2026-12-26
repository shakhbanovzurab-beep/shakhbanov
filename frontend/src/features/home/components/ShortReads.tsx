import Link from "next/link";

import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

import { SectionHead } from "./SectionHead";

/** «Коротко»: четыре материала на одно чтение — время чтения, заголовок, раздел. */
export function ShortReads({ posts, locale }: { posts: PostCardData[]; locale: Locale }) {
  const t = getDictionary(locale);
  return (
    <section className="border-t border-[var(--color-divider)] py-14">
      <SectionHead title={t.shortTitle} hint={t.shortHint} />
      <div className="grid gap-[18px] @min-[760px]/app:grid-cols-2 @min-[900px]/app:grid-cols-4">
        {posts.map((post) => (
          <Link
            key={post.id}
            href={localizedPath(postPath(post), locale)}
            className="lift flex min-h-[170px] flex-col gap-3 rounded-[24px] border border-[var(--color-divider)] p-[22px] hover:bg-[var(--color-surface)]"
          >
            <span className="font-mono text-[13px] text-[var(--color-accent-700)]">
              {formatReadingTime(post.reading_time_minutes, locale)}
            </span>
            <span className="text-[19px] leading-[1.25] font-bold tracking-[-0.015em]">
              {post.title}
            </span>
            <span className="flex-1" />
            <span className="text-[12px] tracking-[0.06em] opacity-60">
              {post.category?.name ?? ""}
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}
