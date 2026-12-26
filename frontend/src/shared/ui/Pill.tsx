import Link from "next/link";
import type { ReactNode } from "react";

const BASE =
  "inline-flex items-center gap-2 rounded-full px-4 py-2 text-[14px] font-bold " +
  "tracking-wide transition-colors";

type PillProps = {
  children: ReactNode;
  className?: string;
};

type PillLinkProps = PillProps & {
  href: string;
  isActive?: boolean;
};

/** Метка-ссылка: фильтр раздела, тег, переход в указатель тем. */
export function PillLink({ href, isActive = false, children, className = "" }: PillLinkProps) {
  const tone = isActive
    ? "bg-[var(--color-text)] text-[var(--color-bg)] border-transparent"
    : "border-[var(--color-divider)] hover:bg-[var(--color-surface)]";
  return (
    <Link href={href} className={`${BASE} border ${tone} ${className}`}>
      {children}
    </Link>
  );
}
