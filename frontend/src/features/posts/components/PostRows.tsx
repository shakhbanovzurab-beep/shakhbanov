import Link from "next/link";

import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { formatDate, formatReadingTime, formatViews } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/**
 * Список материалов строками.
 *
 * Три колонки — рубрика, заголовок с лидом и мета, — как в макете. На ширине
 * ≤900px колонки схлопываются в одну, а мета уходит подстрокой.
 */
export function PostRows({ posts, locale }: { posts: PostCardData[]; locale: Locale }) {
  if (posts.length === 0) return null;

  return (
    <ol className="flex flex-col">
      {posts.map((post) => (
        <li key={post.id}>
          <Link
            href={localizedPath(postPath(post), locale)}
            className="lift grid items-center gap-7 rounded-[20px] border-b border-[var(--color-divider)] px-4 py-7 hover:bg-[var(--color-surface)] @min-[900px]/app:grid-cols-[120px_1fr_200px]"
          >
            <span className="font-[family-name:var(--font-heading)] text-[14px] tracking-[0.06em] opacity-60">
              {post.category?.name ?? ""}
            </span>

            <span className="min-w-0">
              <span className="block font-[family-name:var(--font-heading)] text-[29px] leading-[1.1] tracking-[-0.02em] @max-[900px]/app:text-[clamp(28px,8cqw,40px)]">
                {post.title}
              </span>
              <span className="mt-2 block max-w-[70ch] text-[16px] opacity-74">{post.lead}</span>
            </span>

            <span className="flex gap-4 text-[13px] opacity-64 @min-[900px]/app:flex-col @min-[900px]/app:gap-1 @min-[900px]/app:text-right">
              <span>{formatDate(post.published_at, locale)}</span>
              <span>{formatReadingTime(post.reading_time_minutes, locale)}</span>
              <span>{formatViews(post.stats.views, locale)}</span>
            </span>
          </Link>
        </li>
      ))}
    </ol>
  );
}
