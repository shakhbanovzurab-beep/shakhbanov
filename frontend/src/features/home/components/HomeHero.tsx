import Link from "next/link";

import { ArticleSaveButton } from "@/features/favorites/components/ArticleSaveButton";
import { ContinueReadingPanel } from "@/features/posts/components/ContinueReadingPanel";
import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate, formatReadingTime, formatViews } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/**
 * Кегль заголовка первого экрана по длине заголовка.
 *
 * Макет рассчитан на короткий заголовок («Мозг — не PostgreSQL», 20 знаков):
 * 104 пикселя делают его плакатом. Заголовок в 60–70 знаков тем же кеглем
 * встаёт стеной на весь экран, и лид уходит за сгиб. Ступени выбраны так,
 * чтобы заголовок любой длины держался в две-три строки.
 */
function heroTitleSize(title: string): string {
  if (title.length <= 32) {
    return "text-[clamp(56px,6.4vw,104px)] @max-[900px]/app:text-[clamp(40px,13cqw,72px)]";
  }
  if (title.length <= 56) {
    return "text-[clamp(48px,5.2vw,84px)] @max-[900px]/app:text-[clamp(36px,11cqw,60px)]";
  }
  return "text-[clamp(40px,4.2vw,68px)] @max-[900px]/app:text-[clamp(32px,9cqw,48px)]";
}

/** Первый экран: рубрика с датой, гигантский заголовок, действия и прогресс чтения. */
export function Hero({ post, locale }: { post: PostCardData | undefined; locale: Locale }) {
  const t = getDictionary(locale);
  if (!post) return null;

  return (
    <section className="fu border-b border-[var(--color-divider)] pt-10 pb-14">
      <div className="mb-[26px] flex items-center gap-3.5">
        <span aria-hidden className="size-2 rounded-full bg-[var(--color-accent)]" />
        <span className="text-[12px] font-bold tracking-[0.2em] uppercase">{t.issue}</span>
        <span aria-hidden className="h-px flex-1 bg-[var(--color-divider)]" />
        <span className="text-[12px] tracking-[0.2em] uppercase opacity-64">
          {formatDate(post.published_at, locale)}
        </span>
      </div>

      {/* Заголовок занимает всю ширину, а не левую колонку: гостю панель
          «Продолжить чтение» не показывается, и колонка справа стояла
          пустой, сжимая длинный заголовок в шесть строк. */}
      <h1
        className={`font-[family-name:var(--font-heading)] leading-[0.94] tracking-[-0.035em] text-balance ${heroTitleSize(post.title)}`}
      >
        <Link href={localizedPath(postPath(post), locale)}>{post.title}</Link>
      </h1>

      <div className="mt-7 grid items-end gap-14 @min-[900px]/app:grid-cols-[1.55fr_0.85fr]">
        <div className="min-w-0">
          <p className="max-w-[56ch] text-[20px] leading-[1.6] opacity-[0.82] @max-[900px]/app:text-[16px]">
            {post.lead}
          </p>
          <div className="mt-[30px] flex flex-wrap items-center gap-[22px] @max-[760px]/app:gap-3">
            <Link
              href={localizedPath(postPath(post), locale)}
              className="lift inline-flex items-center gap-2.5 rounded-full bg-[var(--color-accent)] px-[26px] py-3.5 text-[16px] font-bold text-[var(--color-on-accent)] shadow-[var(--shadow-md)] hover:bg-[var(--color-accent-600)]"
            >
              {t.read} <span aria-hidden>→</span>
            </Link>
            {/* Не ссылка в избранное, а сама кнопка сохранения: прежде она
                уводила читателя в пустой раздел, ничего не сохранив. */}
            <ArticleSaveButton postId={post.id} locale={locale} size="lg" />
            {/* Раздел, время чтения, просмотры: от «о чём» к «сколько это стоит». */}
            <div className="flex gap-4 text-[14px] opacity-70">
              {post.category ? (
                <>
                  <span>{post.category.name}</span>
                  <span aria-hidden>·</span>
                </>
              ) : null}
              <span>{formatReadingTime(post.reading_time_minutes, locale)}</span>
              <span aria-hidden>·</span>
              <span>{formatViews(post.stats.views, locale)}</span>
            </div>
          </div>
        </div>

        <ContinueReadingPanel locale={locale} />
      </div>
    </section>
  );
}
