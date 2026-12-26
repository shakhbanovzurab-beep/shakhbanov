"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import type { ContinueReadingItem, Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/**
 * «Продолжить чтение» — персональный блок, загружаемый после гидратации.
 *
 * На сервере он запрашивал прогресс читателя вместе с cookie и этим переводил
 * главную в динамический рендер: страница, одинаковая для всех, переставала
 * кэшироваться из-за блока, который гостю вообще не показывается.
 *
 * Гость и читатель без начатых материалов не видят ничего — как и раньше.
 *
 * Ссылка ведёт не на статью, а на раздел, до которого читатель дошёл: иначе
 * «продолжить» означало бы открыть текст сверху и глазами искать место, где
 * остановился. Якорь сервер отдаёт только если такой раздел есть в
 * показываемой языковой версии, поэтому проверять его здесь нечем.
 */
export function ContinueReadingPanel({ locale }: { locale: Locale }) {
  const [items, setItems] = useState<ContinueReadingItem[]>([]);
  const t = getDictionary(locale);

  useEffect(() => {
    const controller = new AbortController();
    // Язык — явно: продолжить можно только материал на языке этой страницы.
    fetch(`/api/v1/posts/continue?limit=2&locale=${locale}`, {
      signal: controller.signal,
      credentials: "same-origin",
    })
      .then((response) => (response.ok ? response.json() : []))
      .then((data: ContinueReadingItem[]) =>
        setItems(Array.isArray(data) ? data.filter((item) => item.post.locale === locale) : []),
      )
      .catch(() => setItems([]));
    return () => controller.abort();
  }, [locale]);

  if (items.length === 0) return null;

  return (
    <aside className="flex flex-col gap-3.5">
      <p className="text-[11px] tracking-[0.18em] uppercase opacity-60">{t.continueReading}</p>
      {items.map((item) => (
        <Link
          key={item.post.id}
          href={`${localizedPath(postPath(item.post), locale)}${item.anchor ? `#${item.anchor}` : ""}`}
          className="lift block rounded-[24px] bg-[var(--color-surface)] p-[18px] hover:shadow-[var(--shadow-md)]"
        >
          <span className="mb-3 block text-[16px] leading-[1.35] font-semibold">
            {item.post.title}
          </span>
          <span className="block h-1 overflow-hidden rounded-full bg-[color-mix(in_srgb,var(--color-text)_12%,transparent)]">
            <span
              className="block h-full rounded-full bg-[var(--color-accent-2-600)]"
              style={{ width: `${Math.round(item.percent * 100)}%` }}
            />
          </span>
          <span className="mt-2 block text-[12px] opacity-64">
            {locale === "en" ? `${item.minutes_left} min left` : `осталось ${item.minutes_left} мин`}
          </span>
        </Link>
      ))}
    </aside>
  );
}
