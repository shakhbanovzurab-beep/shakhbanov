"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { ADMIN_SECTIONS } from "@/features/admin/sections";
import { ThemeToggle } from "@/features/analytics/components/ThemeToggle";

/**
 * Шапка админки.
 *
 * Заголовок и подпись берутся из описания раздела: адрес — единственный
 * источник правды о том, где мы находимся, и дублировать его пропсами на
 * каждой странице незачем.
 */
export function AdminHeader({ basePath }: { basePath: string }) {
  const pathname = usePathname();
  const section =
    [...ADMIN_SECTIONS]
      .reverse()
      .find((item) => item.slug !== "" && pathname.startsWith(`${basePath}${item.slug}`)) ??
    ADMIN_SECTIONS[0];

  return (
    <header className="adm-head sticky top-0 z-20 flex items-center gap-4 border-b border-[var(--color-divider)] bg-[color-mix(in_srgb,var(--color-bg)_88%,transparent)] px-8 py-[18px] backdrop-blur-[12px]">
      <h1 className="m-0 font-[family-name:var(--font-heading)] text-[20px] font-bold tracking-[-0.025em]">
        {section.title}
      </h1>
      <span className="text-[12.5px] opacity-64">{section.sub}</span>
      <span className="flex-1" />
      <ThemeToggle label="Переключить тему" />
      <Link
        href={`${basePath}/editor`}
        className="flex h-[34px] flex-none items-center rounded-full bg-[var(--color-accent)] px-4 text-[14px] font-bold whitespace-nowrap text-[var(--color-on-accent)]"
      >
        Новая статья
      </Link>
    </header>
  );
}
