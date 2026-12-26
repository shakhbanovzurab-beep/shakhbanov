"use client";

import Link from "next/link";
import { Fragment, type ReactNode } from "react";

type ConsentCheckboxProps = {
  name: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  required?: boolean;
  children: ReactNode;
};

/**
 * Чекбокс согласия: квадрат с галочкой и текст со ссылками на документы.
 *
 * Текст приходит через children, а не через набор пропов: у согласий разный
 * состав ссылок, и перечислять их флагами пришлось бы заново на каждый новый
 * документ.
 */
export function ConsentCheckbox({
  name,
  checked,
  onChange,
  required,
  children,
}: ConsentCheckboxProps) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-[12px] leading-[1.45]">
      <input
        type="checkbox"
        name={name}
        checked={checked}
        required={required}
        onChange={(event) => onChange(event.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden="true"
        className="mt-px grid size-[18px] shrink-0 place-items-center rounded-[7px] border-2 border-[var(--color-text)] opacity-64 transition-colors duration-200 peer-checked:border-[var(--color-accent)] peer-checked:bg-[var(--color-accent)] peer-checked:opacity-100 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--color-accent)]"
      >
        <svg
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="var(--color-on-accent)"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          style={{ opacity: checked ? 1 : 0 }}
        >
          <path d="m5 13 5 5L20 6" />
        </svg>
      </span>
      <span>{children}</span>
    </label>
  );
}

type ConsentTextProps = {
  /** Строка словаря с местами для ссылок: «Я ознакомлен(а) с {privacy}…». */
  template: string;
  /** `hrefLang` — документ на другом языке: ссылка ведёт полной загрузкой. */
  links: Record<string, { href: string; label: string; hrefLang?: string }>;
};

const PLACEHOLDER = /\{(\w+)\}/g;

/** Кусок предложения: обычный текст либо имя ссылки из `links`. */
type Segment = { key: string; text: string; name?: string };

/**
 * Режет шаблон на куски и даёт каждому устойчивый ключ.
 *
 * Ключ — смещение куска в самой строке, а не номер по порядку: при смене
 * языка шаблон другой, смещения другие, и React перерисовывает куски заново
 * вместо того, чтобы переиспользовать соседний по счёту.
 */
function segments(template: string): Segment[] {
  const parts: Segment[] = [];
  let cursor = 0;

  for (const match of template.matchAll(PLACEHOLDER)) {
    const start = match.index;
    if (start > cursor) {
      parts.push({ key: `t${cursor}`, text: template.slice(cursor, start) });
    }
    parts.push({ key: `p${start}`, text: match[0], name: match[1] });
    cursor = start + match[0].length;
  }

  if (cursor < template.length) {
    parts.push({ key: `t${cursor}`, text: template.slice(cursor) });
  }
  return parts;
}

/**
 * Подставляет ссылки в переведённую строку.
 *
 * Собирать текст из кусочков нельзя: в русском и английском ссылки стоят в
 * разных местах предложения, и порядок кусочков пришлось бы держать в коде.
 */
export function ConsentText({ template, links }: ConsentTextProps) {
  return (
    <>
      {segments(template).map((part) => {
        const link = part.name === undefined ? undefined : links[part.name];
        if (!link) return <Fragment key={part.key}>{part.text}</Fragment>;
        // Документ на другом языке открывается полной загрузкой: язык живёт в
        // общем макете, и клиентский переход оставил бы чужую шапку.
        if (link.hrefLang) {
          return (
            <a
              key={part.key}
              href={link.href}
              hrefLang={link.hrefLang}
              target="_blank"
              rel="noopener"
              className="underline underline-offset-2 hover:text-[var(--color-accent-700)]"
            >
              {link.label}
            </a>
          );
        }
        return (
          <Link
            key={part.key}
            href={link.href}
            target="_blank"
            rel="noopener"
            className="underline underline-offset-2 hover:text-[var(--color-accent-700)]"
          >
            {link.label}
          </Link>
        );
      })}
    </>
  );
}
