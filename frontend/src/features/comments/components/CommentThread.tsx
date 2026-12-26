"use client";

import { useState, useTransition, type ReactNode } from "react";

import type { Comment } from "@/shared/api/activity-types";
import { browserLocale } from "@/shared/lib/browser-locale";
import { formatUtcDate } from "@/shared/lib/format";
import { SanitizedHtml } from "@/shared/ui/SanitizedHtml";

import { useVote } from "../useVote";

import { CommentActions, RemoveConfirm } from "./CommentActions";
import { CommentByline } from "./CommentByline";
import { CommentEditor } from "./CommentEditor";
import type { CommentLabels } from "./comment-labels";
import { VoteButtons } from "./VoteButtons";


type CommentThreadProps = {
  comment: Comment;
  index?: number;
  labels: CommentLabels;
  isAuthenticated: boolean;
  /** Куда вести гостя, нажавшего на стрелку. */
  loginHref: string;
  /**
   * Начало адреса страницы читателя: к нему дописывается слаг автора.
   *
   * Строкой, а не функцией: ветка — клиентский компонент, а собирает её
   * серверная страница, и функцию через эту границу не передать. Язык учтён
   * в самом начале адреса.
   */
  authorHrefPrefix: string;
  onReply: (parentId: string) => void;
  /** Комментарий, которому сейчас отвечают; null — никому. */
  replyTo: string | null;
  /**
   * Форма ответа. Приходит готовым узлом, а не собирается здесь: ветка не
   * должна знать, из чего форма состоит, а раскрыта она ровно у одного
   * комментария — у того, чей `id` совпал с `replyTo`.
   */
  replySlot: ReactNode;
  /** Комментарий изменён или удалён — перечитать обсуждение. */
  onChanged: () => void;
};

/**
 * Одна ветка обсуждения.
 *
 * Верхний комментарий выделен поверхностью без рамки, остальные — рамкой без
 * заливки: так в макете отличается TOP. Счёт голосов обновляется оптимистично.
 *
 * Голос привязан к аккаунту, поэтому гостю стрелки ведут на вход, а не молча
 * ничего не делают: кнопка, которая выглядит нажимаемой и не реагирует,
 * читается как поломка.
 */
export function CommentThread({
  comment,
  index = 0,
  labels,
  isAuthenticated,
  loginHref,
  authorHrefPrefix,
  onReply,
  replyTo,
  replySlot,
  onChanged,
}: CommentThreadProps) {
  // У гостя аккаунта нет, значит и страницы нет: подпись остаётся текстом.
  const authorHref = comment.author.slug
    ? `${authorHrefPrefix}/${comment.author.slug}`
    : null;
  const { tally: optimistic, vote, hasFailed, isPending: isVoting } = useVote(comment.id, {
    ups: comment.ups,
    downs: comment.downs,
    myVote: comment.my_vote,
  });
  const [isEditing, setEditing] = useState(false);
  // Спрашиваем прямо в строке действий, а не системным окном: оно выдёргивает
  // из страницы, выглядит чужим и в разных браузерах разное.
  const [isConfirmingRemove, setConfirmingRemove] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const saveEdit = (body: string) => {
    startTransition(async () => {
      const response = await fetch(`/api/v1/comments/${comment.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body_md: body }),
      });
      if (!response.ok) {
        // Правку тоже проверяет модерация, и отказ приходит с причиной.
        const problem = (await response.json().catch(() => ({}))) as {
          error?: { message?: string };
        };
        setEditError(problem.error?.message ?? labels.voteFailed);
        return;
      }
      setEditing(false);
      setEditError(null);
      onChanged();
    });
  };

  const remove = () => {
    setConfirmingRemove(false);
    startTransition(async () => {
      const response = await fetch(`/api/v1/comments/${comment.id}`, { method: "DELETE" });
      if (response.ok) onChanged();
      else setEditError(labels.voteFailed);
    });
  };

  return (
    <li className={comment.depth > 0 ? "cmt-indent" : undefined}>
      <article
        className="rounded-[24px] border p-5"
        style={{
          background: comment.is_top ? "var(--color-surface)" : "transparent",
          borderColor: comment.is_top ? "transparent" : "var(--color-divider)",
        }}
      >
        <header className="mb-2.5 flex items-center gap-[11px]">
          {/* Подпись под репликой ведёт на страницу того, кто её написал.
              Прежде это были буквы и имя текстом: аватар, загруженный в
              кабинете, в обсуждении не появлялся, а посмотреть, кто это,
              было негде — страница читателя существовала, но на неё ниоткуда
              не вели. У гостя слага нет, и подпись остаётся текстом. */}
          <CommentByline author={comment.author} href={authorHref} index={index} />
          {comment.is_top ? (
            <span className="rounded-full bg-[var(--color-accent-200)] px-[9px] py-[3px] text-[11px] font-bold tracking-[0.08em] text-[var(--color-accent-900)]">
              {labels.top}
            </span>
          ) : null}
          <time className="text-[13px] opacity-60" dateTime={comment.created_at}>
            {formatUtcDate(comment.created_at, browserLocale())}
          </time>
        </header>

        {isEditing ? (
          <CommentEditor
            html={comment.body_html}
            labels={labels}
            isPending={isPending}
            error={editError}
            onCancel={() => {
              setEditing(false);
              setEditError(null);
            }}
            onSave={saveEdit}
          />
        ) : (
          <SanitizedHtml html={comment.body_html} className="cmt-text" />
        )}

        {/* Вопрос об удалении занимает весь ряд действий: рядом с «Ответить»
            и «Изменить» он терялся, а его «Удалить» стояло через две кнопки
            от вопроса — и читалось как ещё одно действие, а не как ответ. */}
        <footer
          className="flex flex-wrap items-center gap-x-1.5 gap-y-2"
          data-pending={isPending || isVoting ? "" : undefined}
        >
          {isConfirmingRemove ? (
            <RemoveConfirm
              labels={labels}
              isPending={isPending}
              remove={remove}
              setConfirmingRemove={setConfirmingRemove}
            />
          ) : (
            <CommentActions
              comment={comment}
              labels={labels}
              votes={
                <VoteButtons
                  tally={optimistic}
                  labels={labels}
                  isAuthenticated={isAuthenticated}
                  loginHref={loginHref}
                  onVote={vote}
                />
              }
              hasFailed={hasFailed}
              isEditing={isEditing}
              setEditing={setEditing}
              setConfirmingRemove={setConfirmingRemove}
              onReply={onReply}
            />
          )}
        </footer>
      </article>

      {/* Форма ответа встаёт под тем комментарием, которому отвечают. Раньше
          «Ответить» лишь меняло подпись у формы наверху страницы — на экране
          не происходило ничего, и кнопка читалась как неисправная. */}
      {comment.id === replyTo ? <div className="mt-2 ml-[46px]">{replySlot}</div> : null}

      {comment.replies.length > 0 ? (
        <ul className="mt-2 flex flex-col gap-2">
          {comment.replies.map((reply, replyIndex) => (
            <CommentThread
              key={reply.id}
              comment={reply}
              index={index + replyIndex + 1}
              labels={labels}
              isAuthenticated={isAuthenticated}
              loginHref={loginHref}
              authorHrefPrefix={authorHrefPrefix}
              onReply={onReply}
              replyTo={replyTo}
              replySlot={replySlot}
              onChanged={onChanged}
            />
          ))}
        </ul>
      ) : null}
    </li>
  );
}

