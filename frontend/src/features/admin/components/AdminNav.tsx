"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { ADMIN_SECTIONS } from "@/features/admin/sections";

type AdminNavProps = {
  /** Секретный префикс: адреса в разметке не должны раскрывать /admin. */
  basePath: string;
  badges: Record<string, number>;
};

/**
 * Боковое меню админки.
 *
 * Сворачивается кликом по логотипу — в свёрнутом виде остаются только
 * иконки. На ширине ≤980px превращается в горизонтальную ленту разделов
 * сверху: это делают классы adm-* в globals.css.
 */
export function AdminNav({ basePath, badges }: AdminNavProps) {
  const pathname = usePathname();
  const [isOpen, setOpen] = useState(true);
  const toggleLabel = isOpen ? "Свернуть меню" : "Развернуть меню";

  return (
    <aside
      className="adm-aside sticky top-0 flex h-screen min-h-0 flex-none flex-col gap-[22px] overflow-auto border-r border-[var(--color-divider)] px-3 py-[22px] transition-[width] duration-[280ms] ease-[cubic-bezier(.2,.7,.3,1)]"
      style={{ width: isOpen ? 232 : 68 }}
    >
      <div className="adm-brand flex items-center gap-[11px] px-1">
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          title={toggleLabel}
          aria-label={toggleLabel}
          aria-expanded={isOpen}
          className="flex-none"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.svg" alt="" className="logo-mark block size-[30px]" />
        </button>
        {isOpen ? (
          <>
            <span className="min-w-0 flex-1 leading-[1.1]">
              <span className="block font-[family-name:var(--font-heading)] text-[15px] font-bold tracking-[-0.02em]">
                shakhbanov
              </span>
              <span className="block text-[11px] tracking-[0.16em] uppercase opacity-60">
                admin
              </span>
            </span>
            <button
              type="button"
              onClick={() => setOpen(false)}
              title={toggleLabel}
              aria-label={toggleLabel}
              className="adm-toggle row-h grid size-7 flex-none place-items-center rounded-[9px] opacity-64"
            >
              <svg
                aria-hidden
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M14 6l-6 6 6 6" />
              </svg>
            </button>
          </>
        ) : null}
      </div>

      <nav aria-label="Разделы админки" className="adm-nav flex flex-1 flex-col gap-px overflow-auto">
        {ADMIN_SECTIONS.map((section) => {
          const href = `${basePath}${section.slug}`;
          const isActive =
            section.slug === "" ? pathname === basePath : pathname.startsWith(href);
          const badge = badges[section.slug];
          return (
            <Link
              key={section.key}
              href={href}
              title={section.label}
              aria-current={isActive ? "page" : undefined}
              className="row-h flex items-center gap-2.5 rounded-[12px] px-3 py-[9px] text-[13.5px] font-semibold"
              style={{
                background: isActive ? "var(--color-text)" : "transparent",
                color: isActive ? "var(--color-bg)" : "inherit",
                justifyContent: isOpen ? "flex-start" : "center",
              }}
            >
              <span
                aria-hidden
                className="grid size-5 flex-none place-items-center opacity-80"
                dangerouslySetInnerHTML={{
                  __html: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${section.icon}</svg>`,
                }}
              />
              {isOpen ? <span className="flex-1 truncate">{section.label}</span> : null}
              {isOpen && badge ? (
                <span className="grid h-5 min-w-5 place-items-center rounded-full bg-[var(--color-accent)] px-1.5 text-[12px] font-bold text-[var(--color-on-accent)]">
                  {badge}
                </span>
              ) : null}
            </Link>
          );
        })}
      </nav>

      <div className="adm-user flex items-center gap-2.5 rounded-[14px] bg-[var(--color-surface)] p-2.5">
        <span
          aria-hidden
          className="grid size-[30px] flex-none place-items-center rounded-full bg-[var(--color-accent-2-200)] text-[12px] font-bold text-[var(--color-accent-2-800)]"
        >
          ЗШ
        </span>
        {isOpen ? (
          <span className="min-w-0 flex-1 leading-[1.2]">
            <span className="block text-[14px] font-bold">Зураб</span>
            <span className="block text-[12px] opacity-64">Администратор</span>
          </span>
        ) : null}
      </div>
    </aside>
  );
}
