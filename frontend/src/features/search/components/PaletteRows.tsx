"use client";

/** Строки командной палитры: заголовок секции, действие и найденная запись. */

export function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="px-3.5 pt-2.5 pb-1.5 text-[11px] tracking-[0.16em] uppercase opacity-60">
        {title}
      </p>
      {children}
    </div>
  );
}

export function ActionRow({
  glyph,
  label,
  onSelect,
}: {
  glyph: string;
  label: string;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className="flex w-full items-center gap-3.5 rounded-[16px] px-3.5 py-3 text-left transition-colors hover:bg-[var(--color-surface)]"
    >
      <span aria-hidden className="w-[34px] flex-none text-center">
        {glyph}
      </span>
      <span className="text-[16px] font-semibold">{label}</span>
    </button>
  );
}

export function Row({
  tint,
  badge,
  title,
  meta,
  onSelect,
}: {
  tint: string;
  badge: string;
  title: string;
  meta: string;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className="flex w-full items-center gap-3.5 rounded-[16px] px-3.5 py-3 text-left transition-colors hover:bg-[var(--color-surface)]"
    >
      <span
        aria-hidden
        className={`grid size-[34px] flex-none place-items-center rounded-[11px] text-[14px] font-bold text-[var(--color-accent-900)] ${tint}`}
      >
        {badge}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[16px] font-semibold">{title}</span>
        {meta ? <span className="block truncate text-[13px] opacity-64">{meta}</span> : null}
      </span>
      <kbd aria-hidden className="text-[14px] opacity-50">
        ↵
      </kbd>
    </button>
  );
}
