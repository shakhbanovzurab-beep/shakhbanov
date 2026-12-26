"use client";

import Link from "next/link";

import { useComments } from "../useComments";

import { CommentComposer, type ComposerLabels } from "./CommentComposer";

type CommentSectionProps = {
  postId: string;
  isAuthenticated: boolean;
  /** Имя и аватарка вошедшего — для плашки в редакторе. */
  viewer: { name: string; avatarUrl: string | null } | null;
  /** Адрес входа с возвратом на эту же статью. */
  loginHref: string;
  allCommentsHref: string;
  labels: ComposerLabels & {
    comments: string;
    allComments: string;
    guestPrompt: string;
    guestAction: string;
  };
};

/**
 * Блок комментариев под статьёй.
 *
 * Сами комментарии здесь не показываем: всё обсуждение живёт на отдельной
 * странице «Все комментарии», а под статьёй остаются счётчик, ссылка на
 * обсуждение и редактор. Счётчик грузится после гидратации: он не нужен
 * поисковым роботам и не должен задерживать первый байт статьи.
 *
 * Редактор — общий `CommentComposer`, тот же, что и на странице обсуждения.
 */
export function CommentSection({
  postId,
  isAuthenticated,
  viewer,
  loginHref,
  allCommentsHref,
  labels,
}: CommentSectionProps) {
  const { count, reload } = useComments(postId);

  return (
    <section className="mt-14" aria-label={labels.comments}>
      <div className="mb-[22px] flex flex-wrap items-baseline gap-x-3.5 gap-y-2">
        <h2 className="m-0 text-[30px] tracking-[-0.025em]">
          {labels.comments}
          {/* Счётчик — часть заголовка: так он наследует шрифт и кегль слова «Комментарии». */}
          {count > 0 ? <span className="ml-3 opacity-60">{count}</span> : null}
        </h2>
        <span className="flex-1" />
        <Link href={allCommentsHref} className="text-[14px] font-bold text-[var(--color-accent)]">
          {labels.allComments} →
        </Link>
      </div>

      {isAuthenticated && viewer ? (
        <CommentComposer postId={postId} viewer={viewer} onPosted={reload} labels={labels} />
      ) : (
        <div className="flex flex-wrap items-center gap-4 rounded-[24px] border border-dashed border-[var(--color-divider)] px-5 py-6">
          <p className="m-0 flex-1 text-[15px] opacity-78">{labels.guestPrompt}</p>
          <Link
            href={loginHref}
            className="lift rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-[14px] font-bold whitespace-nowrap text-[var(--color-on-accent)]"
          >
            {labels.guestAction}
          </Link>
        </div>
      )}
    </section>
  );
}
