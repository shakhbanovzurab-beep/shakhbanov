import type { Locale, PostCard as PostCardData } from "@/shared/api/types";

import { FeedCard, type FeedCardLook } from "./FeedCard";

/**
 * Раскладка мозаики: шесть ячеек, дальше узор повторяется.
 *
 * Ширины подобраны так, чтобы ряд закрывался ровно: на шести колонках это
 * 4+2, 2+4 и 3+3, на двух — 2, 1+1, 2, 1+1. Поэтому «шахматка» не рассыпается
 * ни на одном числе материалов, а `grid-flow-dense` добирает дыры, если
 * последний ряд оказался неполным.
 *
 * Классы записаны целиком, а не собраны из кусков: Tailwind ищет их в
 * исходнике по точному совпадению и вычисленную строку не увидит.
 */
const TILES: readonly FeedCardLook[] = [
  {
    span: "@min-[760px]/app:col-span-2 @min-[1100px]/app:col-span-4",
    title: "text-[clamp(30px,4.6cqw,44px)]",
    height: "min-h-[300px]",
    surface: "bg-[var(--color-surface)]",
    tint: "bg-[var(--color-accent-200)] text-[var(--color-accent-900)]",
  },
  {
    span: "@min-[1100px]/app:col-span-2",
    title: "text-[clamp(24px,3cqw,27px)]",
    height: "min-h-[300px]",
    surface: "border border-[var(--color-divider)]",
    tint: "bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-900)]",
  },
  {
    span: "@min-[1100px]/app:col-span-2",
    title: "text-[clamp(24px,3cqw,27px)]",
    height: "min-h-[250px]",
    surface: "bg-[var(--color-accent-2-200)]",
    tint: "bg-[var(--color-bg)] text-[var(--color-text)]",
  },
  {
    span: "@min-[760px]/app:col-span-2 @min-[1100px]/app:col-span-4",
    title: "text-[clamp(26px,3.4cqw,34px)]",
    height: "min-h-[250px]",
    surface: "border border-[var(--color-divider)]",
    tint: "bg-[var(--color-neutral-200)] text-[var(--color-text)]",
  },
  {
    span: "@min-[1100px]/app:col-span-3",
    title: "text-[clamp(26px,3.4cqw,32px)]",
    height: "min-h-[260px]",
    surface: "bg-[var(--color-accent-200)]",
    tint: "bg-[var(--color-bg)] text-[var(--color-text)]",
  },
  {
    span: "@min-[1100px]/app:col-span-3",
    title: "text-[clamp(26px,3.4cqw,32px)]",
    height: "min-h-[260px]",
    surface: "bg-[var(--color-surface)]",
    tint: "bg-[var(--color-accent-300)] text-[var(--color-accent-900)]",
  },
];

/**
 * Мозаика материалов.
 *
 * Серверный компонент: карточки — основная часть страницы, и держать их на
 * клиенте значило бы тащить в бандл весь список ради разметки без состояния.
 */
export function PostMosaic({
  posts,
  locale,
  fallbackKicker,
}: {
  posts: PostCardData[];
  locale: Locale;
  /** Чем подписать карточку материала без раздела. */
  fallbackKicker: string;
}) {
  if (posts.length === 0) return null;

  return (
    <div className="grid grid-flow-dense gap-6 @min-[760px]/app:grid-cols-2 @min-[1100px]/app:grid-cols-6">
      {posts.map((post, index) => (
        <FeedCard
          key={post.id}
          post={post}
          locale={locale}
          look={TILES[index % TILES.length]}
          kicker={fallbackKicker}
          prefetch={index === 0}
        />
      ))}
    </div>
  );
}
