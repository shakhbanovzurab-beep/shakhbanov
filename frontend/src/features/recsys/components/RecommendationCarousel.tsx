import Link from "next/link";

import { CarouselNav } from "@/features/recsys/components/CarouselNav";
import type { Locale, RecommendationItem } from "@/shared/api/types";
import { formatReadingTime, formatViews } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

const TRACK_ID = "recs-track";

/**
 * Карусель рекомендаций.
 *
 * Карточки по 280px со scroll-snap; на ширине ≤760px — 82% контейнера, как в
 * прототипе. Прокрутка нативная: горизонтальный список не нуждается в
 * JavaScript и остаётся доступным с клавиатуры, стрелки лишь дополняют её.
 */
export function RecommendationCarousel({
  items,
  locale,
  title,
  hint,
}: {
  items: RecommendationItem[];
  locale: Locale;
  title: string;
  hint?: string;
}) {
  if (items.length === 0) return null;

  return (
    <section aria-label={title}>
      <div className="mb-5 flex items-baseline gap-3.5 @max-[760px]/app:flex-wrap">
        <h2 className="m-0 text-[30px] tracking-[-0.03em]">{title}</h2>
        {hint ? (
          <span className="text-[13px] opacity-60 @max-[760px]/app:hidden">{hint}</span>
        ) : null}
        <div className="flex-1" />
        <CarouselNav
          trackId={TRACK_ID}
          labels={locale === "en" ? ["Previous", "Next"] : ["Назад", "Вперёд"]}
        />
      </div>

      <ul
        id={TRACK_ID}
        className="flex snap-x snap-mandatory gap-[18px] overflow-x-auto scroll-smooth pb-1.5"
      >
        {items.map((item) => (
          <li
            key={item.post.id}
            className="flex min-h-[190px] flex-none basis-[280px] snap-start @max-[760px]/app:basis-[82%]"
          >
            <Link
              href={localizedPath(postPath(item.post), locale)}
              className="lift flex flex-1 flex-col gap-3 rounded-[24px] bg-[var(--color-surface)] p-[22px] hover:shadow-[var(--shadow-md)]"
            >
              <span className="text-[11px] tracking-[0.06em] opacity-64">
                {item.post.category?.name ?? ""}
              </span>
              <span className="font-[family-name:var(--font-heading)] text-[21px] leading-[1.14] tracking-[-0.02em]">
                {item.post.title}
              </span>
              <span className="flex-1" />
              <span className="text-[13px] opacity-64">
                {formatReadingTime(item.post.reading_time_minutes, locale)} ·{" "}
                {formatViews(item.post.stats.views, locale)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
