"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { useComments, type CommentSort } from "../useComments";

import { CommentComposer, type ComposerLabels } from "./CommentComposer";
import { CommentThread } from "./CommentThread";

type BoardLabels = ComposerLabels & {
  comments: string;
  sort: string;
  newest: string;
  popular: string;
  reply: string;
  empty: string;
  top: string;
  up: string;
  down: string;
  voteGuest: string;
  voteFailed: string;
  edit: string;
  remove: string;
  removeConfirm: string;
  save: string;
  cancel: string;
  guestPrompt: string;
  guestAction: string;
};

type CommentsBoardProps = {
  postId: string;
  postTitle: string;
  postHref: string;
  loginHref: string;
  /** Начало адреса страницы читателя: к нему дописывается слаг автора. */
  authorHrefPrefix: string;
  isAuthenticated: boolean;
  viewer: { name: string; avatarUrl: string | null } | null;
  labels: BoardLabels;
};

/**
 * Отдельная страница обсуждения.
 *
 * От блока под статьёй отличается заголовком первого уровня, переключателем
 * сортировки и самим деревом веток. Редактор общий: раньше здесь стояла своя
 * однострочная форма, и две формы жили каждая своей жизнью.
 *
 * Ответ на комментарий вводится в тот же редактор — он лишь получает
 * `parentId` и другую подпись поля, а не превращается в третью форму.
 */
export function CommentsBoard({
  postId,
  postTitle,
  postHref,
  loginHref,
  authorHrefPrefix,
  isAuthenticated,
  viewer,
  labels,
}: CommentsBoardProps) {
  const [sort, setSort] = useState<CommentSort>("new");
  const { comments, count, reload } = useComments(postId, sort);
  const [replyTo, setReplyTo] = useState<string | null>(null);

  // После публикации ветка ответа закрывается сама: отвечать второй раз тому
  // же комментарию человек обычно не собирается.
  const posted = useCallback(() => {
    setReplyTo(null);
    reload();
  }, [reload]);

  // Форма ответа собирается один раз и уходит вниз готовым узлом: раскрыта
  // она у одного комментария, и держать по редактору на каждую ветку незачем.
  const replySlot =
    replyTo !== null && isAuthenticated && viewer ? (
      <div>
        <CommentComposer
          postId={postId}
          viewer={viewer}
          parentId={replyTo}
          placeholder={labels.reply}
          onPosted={posted}
          labels={labels}
        />
        <button
          type="button"
          onClick={() => setReplyTo(null)}
          className="mt-1.5 rounded-full px-3 py-1 text-[13px] font-semibold opacity-64 hover:opacity-100"
        >
          {labels.cancel}
        </button>
      </div>
    ) : null;

  return (
    <main className="fu mx-auto max-w-[840px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <Link href={postHref} className="mb-[18px] block text-[14px] opacity-70 hover:opacity-100">
        ← {postTitle}
      </Link>

      <h1 className="m-0 mb-2 text-[46px] tracking-[-0.035em] @max-[900px]/app:text-[clamp(28px,8cqw,40px)]">
        {labels.comments}
        {/* Счётчик — часть заголовка: так он наследует шрифт и кегль слова
            «Комментарии», как и в блоке под статьёй. */}
        {count > 0 ? <span className="ml-3 opacity-60">{count}</span> : null}
      </h1>

      <div className="flex gap-4 border-b border-[var(--color-divider)] py-[18px] text-[14px]">
        <span className="opacity-64">{labels.sort}:</span>
        {(["new", "popular"] as const).map((value) => (
          <button
            key={value}
            type="button"
            onClick={() => setSort(value)}
            aria-pressed={sort === value}
            className="font-bold"
            style={{ color: sort === value ? "var(--color-accent)" : "inherit" }}
          >
            {value === "new" ? labels.newest : labels.popular}
          </button>
        ))}
      </div>

      <div className="mt-6 mb-[34px]">
        {isAuthenticated && viewer ? (
          <CommentComposer postId={postId} viewer={viewer} onPosted={posted} labels={labels} />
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
      </div>

      {comments.length > 0 ? (
        <ul className="flex flex-col gap-2">
          {comments.map((comment, index) => (
            <CommentThread
              key={comment.id}
              comment={comment}
              index={index}
              labels={labels}
              isAuthenticated={isAuthenticated}
              loginHref={loginHref}
              authorHrefPrefix={authorHrefPrefix}
              onReply={setReplyTo}
              replyTo={replyTo}
              replySlot={replySlot}
              onChanged={reload}
            />
          ))}
        </ul>
      ) : (
        <p className="text-[15px] opacity-60">{labels.empty}</p>
      )}
    </main>
  );
}
