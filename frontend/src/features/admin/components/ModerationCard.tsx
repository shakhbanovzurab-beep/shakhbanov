"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { ModerationItem } from "@/features/admin/api/queries";

const SPAM_THRESHOLD = 0.7;
const TOXICITY_THRESHOLD = 0.6;

/** Карточка комментария в очереди премодерации с подсказками автопроверки. */
export function ModerationCard({ item }: { item: ModerationItem }) {
  const router = useRouter();
  const [isResolved, setResolved] = useState(false);
  const [isPending, startTransition] = useTransition();

  const decide = (status: "approved" | "rejected" | "spam") => {
    startTransition(async () => {
      const response = await fetch(`/api/v1/moderation/comments/${item.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (response.ok) {
        setResolved(true);
        router.refresh();
      }
    });
  };

  if (isResolved) return null;

  const isFlagged =
    (item.ai_spam_score ?? 0) >= SPAM_THRESHOLD ||
    (item.ai_toxicity_score ?? 0) >= TOXICITY_THRESHOLD;

  return (
    <article className="rounded-2xl border border-[var(--color-divider)] p-5">
      <header className="mb-3 flex flex-wrap items-center gap-3">
        <span
          aria-hidden
          className="flex size-9 items-center justify-center rounded-full bg-[var(--color-surface)] text-[14px] font-bold"
        >
          {item.author_initials}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[16px] font-bold">{item.author_name}</p>
          <p className="truncate text-[14px] opacity-60">{item.post_title}</p>
        </div>
        <span
          className={`rounded-full px-2.5 py-1 text-[12px] font-bold ${
            isFlagged ? "bg-[var(--color-accent-200)] text-[var(--color-accent-900)]" : "bg-[var(--color-surface)]"
          }`}
        >
          {item.flag_label}
        </span>
      </header>

      <p className="text-[16px] leading-relaxed">{item.body_md}</p>

      {item.ai_verdict ? (
        <p className="mt-3 text-[14px] opacity-70">
          <span className="font-bold">Leo:</span> {item.ai_verdict}
        </p>
      ) : null}

      <footer className="mt-4 flex gap-2" data-pending={isPending ? "" : undefined}>
        <button
          type="button"
          onClick={() => decide("approved")}
          disabled={isPending}
          className="rounded-full bg-[var(--color-accent-2-600)] px-4 py-2 text-[14px] font-bold text-[var(--color-on-accent)] disabled:opacity-50"
        >
          Одобрить
        </button>
        <button
          type="button"
          onClick={() => decide("rejected")}
          disabled={isPending}
          className="rounded-full border border-[var(--color-divider)] px-4 py-2 text-[14px] font-bold disabled:opacity-50"
        >
          Отклонить
        </button>
        <button
          type="button"
          onClick={() => decide("spam")}
          disabled={isPending}
          className="rounded-full border border-[var(--color-divider)] px-4 py-2 text-[14px] font-bold opacity-80 disabled:opacity-40"
        >
          Спам
        </button>
      </footer>
    </article>
  );
}
