import Link from "next/link";

import { SectionHead } from "@/features/home/components/SectionHead";
import { FeedCard, type FeedCardLook } from "@/features/posts/components/FeedCard";
import type { Locale, PostCard } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

/**
 * Вид карточки новости — тот же, что у карточек ленты статей. Ширина ячейки
 * задаётся списком, а не карточкой: на телефоне это лента с прокруткой, на
 * широком экране — сетка.
 */
const NEWS_CARD: FeedCardLook = {
  span: "",
  title: "text-[clamp(22px,2.4cqw,26px)]",
  height: "h-full min-h-[240px]",
  surface: "border border-[var(--color-divider)] bg-[var(--color-bg)]",
  tint: "bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-900)]",
};

/**
 * «Новости» на главной: последние заметки раздела `/news` (D-09, N-01) и
 * ссылка на весь архив. Новости стоят отдельно от ленты статей — у них другой
 * ритм и другой срок жизни, и смешанная лента прятала бы и то и другое.
 *
 * На телефоне карточки идут горизонтальной лентой с прилипанием: четыре
 * карточки подряд растянули бы первый экран, а край следующей показывает,
 * что новостей больше одной. С планшета — обычная сетка.
 */
export function LatestNews({ news, locale }: { news: PostCard[]; locale: Locale }) {
  const t = getDictionary(locale);
  return (
    <section aria-labelledby="home-news" className="border-b border-[var(--color-divider)] py-14">
      <SectionHead id="home-news" title={t.news} hint={t.newsHint}>
        <span className="flex-1" />
        <Link
          href={localizedPath("/news", locale)}
          className="text-[14px] font-bold whitespace-nowrap text-[var(--color-accent-700)]"
        >
          {t.allNews} →
        </Link>
      </SectionHead>
      <ol
        aria-label={t.news}
        className="m-0 flex list-none snap-x snap-mandatory gap-4 overflow-x-auto overscroll-x-contain p-0 pb-2 [scrollbar-width:none] @max-[759px]/app:-mx-5 @max-[759px]/app:scroll-px-5 @max-[759px]/app:px-5 @min-[760px]/app:grid @min-[760px]/app:grid-cols-2 @min-[760px]/app:gap-6 @min-[760px]/app:overflow-visible @min-[1100px]/app:grid-cols-4"
      >
        {news.map((item) => (
          <li
            key={item.id}
            className={`${news.length > 1 ? "w-[84%]" : "w-full"} shrink-0 snap-start @min-[760px]/app:w-auto`}
          >
            <FeedCard post={item} locale={locale} look={NEWS_CARD} kicker={t.news} />
          </li>
        ))}
      </ol>
    </section>
  );
}
