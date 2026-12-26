import Link from "next/link";

import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate, formatReadingTime, formatViews } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/** Как выглядит карточка: место в сетке, фон, размер заголовка и цвет плашки рубрики. */
export type FeedCardLook = {
  span: string;
  title: string;
  height: string;
  surface: string;
  tint: string;
};

/**
 * Карточка ленты главной: плашка рубрики, заголовок, лид и строка «дата ·
 * время чтения · просмотры». Одна на ленту статей и на блок новостей — у
 * читателя главной одни и те же карточки, а не два вида для одного и того же.
 *
 * Серверный компонент: карточки — основная часть страницы, и держать их на
 * клиенте значило бы тащить в бандл список ради разметки без состояния.
 */
export function FeedCard({
  post,
  locale,
  look,
  kicker,
  prefetch = false,
}: {
  post: PostCardData;
  locale: Locale;
  look: FeedCardLook;
  /** Подпись плашки, когда у материала нет рубрики. */
  kicker: string;
  prefetch?: boolean;
}) {
  return (
    <article
      className={`lift @container/tile relative flex min-w-0 flex-col gap-3.5 overflow-hidden rounded-[28px] p-[26px] hover:shadow-[var(--shadow-lg)] ${look.span} ${look.height} ${look.surface}`}
    >
      <p className="flex items-center gap-2.5">
        <span className={`rounded-full px-[11px] py-1 text-[11px] font-bold tracking-[0.06em] ${look.tint}`}>
          {post.category?.name ?? kicker}
        </span>
        {post.is_new ? (
          <span className="text-[11px] font-bold tracking-[0.1em] text-[var(--color-accent)] uppercase">
            {getDictionary(locale).newBadge}
          </span>
        ) : null}
      </p>

      {/* h2 у первой ячейки и h3 у остальных сделали бы уровни заголовков
          зависящими от позиции в сетке; для читалки и краулера все карточки
          равнозначны, поэтому уровень один. */}
      <h3
        className={`font-[family-name:var(--font-heading)] leading-[1.06] tracking-[-0.02em] text-pretty ${look.title}`}
      >
        <Link
          href={localizedPath(postPath(post), locale)}
          prefetch={prefetch}
          className="after:absolute after:inset-0"
        >
          {post.title}
        </Link>
      </h3>

      <p className="line-clamp-3 text-[16px] leading-[1.55] opacity-78">{post.lead}</p>
      <span className="flex-1" />

      <p className="flex flex-wrap items-center gap-3 text-[13px] opacity-64">
        <time dateTime={post.published_at ?? undefined}>{formatDate(post.published_at, locale)}</time>
        <span aria-hidden>·</span>
        <span>{formatReadingTime(post.reading_time_minutes, locale)}</span>
        <span aria-hidden>·</span>
        <span>{formatViews(post.stats.views, locale)}</span>
      </p>
    </article>
  );
}
