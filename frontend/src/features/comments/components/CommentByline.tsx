"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import type { CommentAuthor } from "@/shared/api/activity-types";
import { Avatar } from "@/shared/ui/Avatar";

/** Тона аватарок в ветке — TINTS прототипа по кругу. */
const TINTS = [
  "var(--color-accent-200)",
  "var(--color-accent-2-200)",
  "var(--color-neutral-200)",
  "var(--color-accent-300)",
] as const;

/**
 * Подпись под репликой: аватар и имя.
 *
 * Оборачивается в ссылку только тогда, когда вести есть куда. Ссылка в никуда
 * хуже её отсутствия: читатель нажимает и попадает на «страница не найдена».
 */
function AuthorLink({
  href,
  name,
  children,
}: {
  href: string | null;
  name: string;
  children: ReactNode;
}) {
  if (href === null) {
    return <span className="flex items-center gap-[11px]">{children}</span>;
  }
  return (
    <Link
      href={href}
      title={name}
      className="flex items-center gap-[11px] transition-opacity hover:opacity-75"
    >
      {children}
    </Link>
  );
}

/** Две первые буквы имени — как в аватарке прототипа. */
function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

/** Подпись реплики: аватар или буквы имени, само имя и ссылка на страницу автора. */
export function CommentByline({
  author,
  href,
  index,
}: {
  author: CommentAuthor;
  href: string | null;
  index: number;
}) {
  return (
    <AuthorLink href={href} name={author.display_name}>
      {author.avatar_url ? (
        <Avatar name={author.display_name} src={author.avatar_url} size={32} />
      ) : (
        <span
          aria-hidden
          className="grid size-8 flex-none place-items-center rounded-full text-[13px] font-bold text-[var(--color-accent-900)]"
          style={{ background: TINTS[index % TINTS.length] }}
        >
          {initials(author.display_name)}
        </span>
      )}
      <span className="text-[15px] font-bold">{author.display_name}</span>
    </AuthorLink>
  );
}
