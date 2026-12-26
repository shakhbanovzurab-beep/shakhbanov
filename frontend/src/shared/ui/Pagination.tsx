import Link from "next/link";

import type { Locale } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";
import { pageUrl } from "@/shared/lib/seo";

/** Сколько соседей текущей страницы показывать по каждую сторону. */
const NEIGHBOURS = 1;
const GAP = "gap" as const;

type Slot = number | typeof GAP;

/**
 * Номера страниц с многоточиями.
 *
 * Первая и последняя видны всегда: это точки входа краулера в оба конца
 * списка. Всё, что между ними и не соседствует с текущей, сворачивается.
 */
function slots(page: number, total: number): Slot[] {
  const shown = new Set<number>([1, total]);
  for (let offset = -NEIGHBOURS; offset <= NEIGHBOURS; offset += 1) {
    const candidate = page + offset;
    if (candidate >= 1 && candidate <= total) shown.add(candidate);
  }

  const result: Slot[] = [];
  let previous = 0;
  for (const number of [...shown].sort((a, b) => a - b)) {
    if (previous > 0 && number - previous > 1) result.push(GAP);
    result.push(number);
    previous = number;
  }
  return result;
}

const CELL =
  "grid h-10 min-w-10 place-items-center rounded-full px-3 text-[14px] font-bold transition-colors";

export type PaginationLabels = { nav: string; previous: string; next: string; page: string };

/**
 * Постраничная навигация списка.
 *
 * Ссылками, а не кнопкой «показать ещё»: краулер не нажимает кнопок, и без
 * настоящих адресов вторая страница ленты для него не существует.
 */
export function Pagination({
  basePath,
  query,
  page,
  totalPages,
  locale,
  labels,
}: {
  basePath: string;
  /** Уже собранная строка фильтров без номера страницы. */
  query: string;
  page: number;
  totalPages: number;
  locale: Locale;
  labels: PaginationLabels;
}) {
  if (totalPages <= 1) return null;
  const href = (number: number) => localizedPath(pageUrl(basePath, number, query), locale);

  return (
    <nav aria-label={labels.nav} className="mt-12 flex justify-center">
      <ul className="flex flex-wrap items-center gap-1.5">
        {page > 1 ? (
          <li>
            <Link href={href(page - 1)} rel="prev" className={`${CELL} lift border border-[var(--color-divider)] hover:bg-[var(--color-surface)]`}>
              ← {labels.previous}
            </Link>
          </li>
        ) : null}

        {slots(page, totalPages).map((slot, index) =>
          slot === GAP ? (
            // Ключ по позиции: разрыв не имеет собственной сущности, и в
            // списке номеров их не бывает больше двух.
            <li key={`gap-${index}`} aria-hidden className="px-1 opacity-50">
              …
            </li>
          ) : (
            <li key={slot}>
              <Link
                href={href(slot)}
                aria-label={`${labels.page} ${slot}`}
                aria-current={slot === page ? "page" : undefined}
                className={
                  slot === page
                    ? `${CELL} bg-[var(--color-accent)] text-[var(--color-on-accent)]`
                    : `${CELL} lift border border-[var(--color-divider)] hover:bg-[var(--color-surface)]`
                }
              >
                {slot}
              </Link>
            </li>
          ),
        )}

        {page < totalPages ? (
          <li>
            <Link href={href(page + 1)} rel="next" className={`${CELL} lift border border-[var(--color-divider)] hover:bg-[var(--color-surface)]`}>
              {labels.next} →
            </Link>
          </li>
        ) : null}
      </ul>
    </nav>
  );
}
