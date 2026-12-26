"use client";

import { LeoFace } from "./LeoFace";

/** Шапка панели Leo: лицо, настроение и кнопки окна. */

/**
 * Шапка панели: лицо, живая строка и кнопки.
 *
 * Отдельным компонентом, потому что к переписке отношения не имеет и её
 * состоянием не пользуется — только своими пропсами.
 */
export function PanelHeader({
  mood,
  isFull,
  onReset,
  onToggleFull,
  onClose,
  labels,
}: {
  mood: string;
  isFull: boolean;
  onReset: () => void;
  onToggleFull: () => void;
  onClose: () => void;
  labels: { add: string; exit: string; full: string; close: string };
}) {
  return (
      <header className="flex items-center gap-0.5 border-b border-[var(--color-divider)] py-4 pr-3.5 pl-[18px]">
        <span className="mr-3">
          <LeoFace size={34} eyeHeight={10} radius="11px" gap={6} />
        </span>
        <div className="mr-2 min-w-0 flex-1 leading-[1.2]">
          <p className="text-[16px] font-bold">Leo</p>
          <p className="flex items-start gap-1.5 text-[12px] opacity-70">
            <span
              aria-hidden
              className="mt-[5px] size-1.5 flex-none rounded-full bg-[var(--color-accent-2)]"
            />
            {/* Мысль просят короткой, чтобы она умещалась в строку, но
                вторая при нужде разрешена: обрезанная шутка хуже
                перенесённой. Место под неё не резервируется — на короткой
                мысли это была бы дыра под текстом.

                key по тексту: новая мысль — новый узел, и она проявляется,
                а не подменяется на месте. */}
            <span key={mood} className="leo-mood line-clamp-2">
              {mood}
            </span>
          </p>
        </div>
        <HeaderButton label={labels.add} onClick={onReset}>
          <path d="M12 5v14" />
          <path d="M5 12h14" />
        </HeaderButton>
        {/* На телефоне панель и так во весь экран: развернуть её некуда, а
            кнопка Leo скрыта под ней. Поэтому там вместо «развернуть» —
            «закрыть», а на широком экране наоборот: закрывает кнопка Leo. */}
        <HeaderButton
          label={isFull ? labels.exit : labels.full}
          onClick={onToggleFull}
          className="leo-wide-only"
        >
          {isFull ? (
            <>
              <path d="M9.5 4.5v5h-5" />
              <path d="M14.5 19.5v-5h5" />
            </>
          ) : (
            <>
              <path d="M14.5 4.5h5v5" />
              <path d="M9.5 19.5h-5v-5" />
            </>
          )}
        </HeaderButton>
        <HeaderButton label={labels.close} onClick={onClose} className="leo-narrow-only">
          <path d="M6 6l12 12" />
          <path d="M18 6L6 18" />
        </HeaderButton>
      </header>
  );
}

/** Иконка-кнопка в шапке панели: 30×30 (на телефоне 40×40), приглушённая до наведения. */
function HeaderButton({
  label,
  onClick,
  className = "",
  children,
}: {
  label: string;
  onClick: () => void;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className={`leo-hbtn grid size-[30px] place-items-center rounded-[9px] opacity-64 transition-[opacity,background] hover:bg-[var(--color-surface)] hover:opacity-100 ${className}`}
    >
      <svg
        aria-hidden
        width="16"
        height="16"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {children}
      </svg>
    </button>
  );
}
