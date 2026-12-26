import Link from "next/link";

import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate, formatReadingTime, formatViews } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/** Размеры карточки соответствуют сетке ленты из черновика. */
type CardSize = "compact" | "regular" | "feature";

const TITLE_CLASSES: Record<CardSize, string> = {
  compact: "text-[25px] leading-[1.06]",
  regular: "text-[27px] leading-[1.08]",
  feature: "text-[42px] leading-[0.98]",
};

const PADDING_CLASSES: Record<CardSize, string> = {
  compact: "p-5",
  regular: "p-6",
  feature: "p-8",
};

type PostCardProps = {
  post: PostCardData;
  locale: Locale;
  size?: CardSize;
  className?: string;
  /** Минимальная высота ячейки: её задаёт editorial-сетка главной. */
  minHeight?: number;
};

/**
 * Карточка материала.
 *
 * Серверный компонент: карточки составляют основную часть страницы, и держать
 * их на клиенте значило бы тащить в бандл весь список.
 */
export function PostCard({
  post,
  locale,
  size = "regular",
  className = "",
  minHeight,
}: PostCardProps) {
  return (
    <article
      style={minHeight ? { minHeight } : undefined}
      className={`lift group relative flex h-full flex-col justify-between overflow-hidden rounded-[20px] border border-[var(--color-divider)] ${PADDING_CLASSES[size]} ${className}`}
    >
      <div className="flex items-center gap-3 text-[11px] font-bold tracking-[0.16em] uppercase opacity-64">
        {post.category ? (
          <span className="tracking-[0.06em] normal-case">{post.category.name}</span>
        ) : null}
        {post.is_new ? (
          <span className="rounded-full bg-[var(--color-accent-200)] px-2 py-0.5 text-[var(--color-accent-900)]">{getDictionary(locale).newBadge}</span>
        ) : null}
      </div>

      <h3 className={`mt-4 font-bold ${TITLE_CLASSES[size]}`}>
        <Link href={localizedPath(postPath(post), locale)} className="after:absolute after:inset-0">
          {post.title}
        </Link>
      </h3>

      {size !== "compact" ? (
        <p className="mt-3 line-clamp-3 text-[16px] leading-[1.55] opacity-80">{post.lead}</p>
      ) : null}

      <footer className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] opacity-60">
        <time dateTime={post.published_at ?? undefined}>
          {formatDate(post.published_at, locale)}
        </time>
        <span>{formatReadingTime(post.reading_time_minutes, locale)}</span>
        <span>
          {formatViews(post.stats.views, locale)}
        </span>
      </footer>
    </article>
  );
}
