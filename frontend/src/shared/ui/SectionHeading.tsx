import Link from "next/link";
import type { ReactNode } from "react";

type SectionHeadingProps = {
  title: string;
  /**
   * Уровень заголовка.
   *
   * По умолчанию h2 — компонент задумывался для секций внутри страницы.
   * Но страница серии состоит из него одного, и без h1 она оставалась
   * единственным типом страниц сайта вовсе без заголовка первого уровня,
   * при том что у серий самый высокий приоритет в карте сайта.
   */
  as?: "h1" | "h2";
  hint?: string;
  kicker?: string;
  action?: { href: string; label: string };
  children?: ReactNode;
};

/** Заголовок секции с необязательной подписью и ссылкой «все материалы». */
export function SectionHeading({
  title,
  hint,
  kicker,
  action,
  children,
  as: Heading = "h2",
}: SectionHeadingProps) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        {kicker ? (
          <p className="mb-2 text-[12px] font-bold tracking-[0.14em] uppercase opacity-64">
            {kicker}
          </p>
        ) : null}
        <Heading className="text-[28px] leading-none">{title}</Heading>
        {hint ? <p className="mt-2 text-[16px] opacity-70">{hint}</p> : null}
        {children}
      </div>
      {action ? (
        <Link
          href={action.href}
          className="rounded-full border border-[var(--color-divider)] px-4 py-2 text-[14px] font-bold transition-colors hover:bg-[var(--color-surface)]"
        >
          {action.label}
        </Link>
      ) : null}
    </div>
  );
}
