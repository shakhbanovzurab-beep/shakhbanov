"use client";

import { useEffect, useState } from "react";

import type { TocItem } from "@/shared/api/types";

/**
 * Оглавление статьи.
 *
 * Активный пункт помечен акцентной полосой слева: колонка пунктов стоит на
 * общей линии 1px, а активный элемент перекрывает её собственной границей.
 *
 * Заголовок — кнопка: у длинных разборов оглавление занимает боковину
 * целиком, и свернуть его должно быть можно, не уходя со страницы.
 * Наблюдатель продолжает работать и в свёрнутом виде — читатель разворачивает
 * оглавление там, где стоит, а не там, где свернул.
 *
 * Список прокручивается внутри себя. Родитель ограничивает боковину высотой
 * экрана, но без собственной прокрутки список этот предел просто перерастал:
 * у руководства на два десятка разделов последние пункты уезжали под сгиб —
 * их нельзя было ни увидеть, ни нажать, — а хвост списка ложился поверх
 * подвала. `min-h-0` здесь обязателен: элемент flex-колонки по умолчанию не
 * сжимается меньше своего содержимого, и без него `overflow-y` не включается.
 */
export function TableOfContents({ items, title }: { items: TocItem[]; title: string }) {
  const [activeAnchor, setActiveAnchor] = useState(items[0]?.anchor ?? "");
  const [isOpen, setOpen] = useState(true);

  useEffect(() => {
    if (items.length === 0) return;

    // IntersectionObserver дешевле, чем пересчёт позиций на каждый скролл.
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]?.target.id) setActiveAnchor(visible[0].target.id);
      },
      { rootMargin: "-120px 0px -70% 0px" },
    );

    for (const item of items) {
      const element = document.getElementById(item.anchor);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, [items]);

  if (items.length === 0) return null;

  return (
    <nav aria-label={title} className="flex min-h-0 flex-col">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={isOpen}
        className="mb-3.5 flex w-full shrink-0 items-center gap-2 text-[11px] tracking-[0.18em] uppercase opacity-60 transition-opacity hover:opacity-100"
      >
        <span className="flex-1 text-left">{title}</span>
        <svg
          aria-hidden
          width="11"
          height="11"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="flex-none transition-transform duration-200"
          style={{ transform: isOpen ? "rotate(0deg)" : "rotate(-90deg)" }}
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      <ul
        hidden={!isOpen}
        className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto overscroll-contain border-l border-[var(--color-divider)]"
      >
        {items.map((item) => {
          const isActive = item.anchor === activeAnchor;
          return (
            <li key={item.anchor}>
              <a
                href={`#${item.anchor}`}
                aria-current={isActive ? "location" : undefined}
                className="-ml-px block border-l-2 px-3.5 py-2 text-[14px] leading-[1.4] transition-[color,border-color] duration-[250ms] hover:text-[var(--color-accent)]"
                style={{
                  paddingLeft: 14 + (item.level - 2) * 10,
                  fontWeight: isActive ? 700 : 500,
                  color: isActive
                    ? "var(--color-text)"
                    : "color-mix(in srgb, var(--color-text) 55%, transparent)",
                  borderColor: isActive ? "var(--color-accent)" : "transparent",
                }}
              >
                {item.title}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
