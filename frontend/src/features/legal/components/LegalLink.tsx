import Link from "next/link";
import type { ReactNode } from "react";

import type { Locale } from "@/shared/api/types";

import { LEGAL_LOCALE, legalHref, type LegalSlug } from "../lib/model";

type LegalLinkProps = {
  slug: LegalSlug;
  /** Язык страницы, с которой ведёт ссылка. */
  locale: Locale;
  className?: string;
  /** Документ открывается рядом: так ведут ссылки из форм согласия. */
  newTab?: boolean;
  children: ReactNode;
};

/**
 * Ссылка на юридический документ.
 *
 * Документ существует только по-русски (см. `LEGAL_LOCALE`), поэтому с
 * английской страницы это единственная намеренная ссылка на другой язык:
 * адрес русский, а `hrefLang="ru"` честно предупреждает об этом и браузер, и
 * краулер. Переход — полной загрузкой (`<a>`): язык живёт в общем макете, и
 * мягкий переход оставил бы английскую шапку над русским документом.
 */
export function LegalLink({ slug, locale, className, newTab = false, children }: LegalLinkProps) {
  const tab = newTab ? { target: "_blank", rel: "noopener" } : {};
  if (locale === LEGAL_LOCALE) {
    return (
      <Link href={legalHref(slug)} className={className} {...tab}>
        {children}
      </Link>
    );
  }
  return (
    <a href={legalHref(slug)} hrefLang={LEGAL_LOCALE} className={className} {...tab}>
      {children}
    </a>
  );
}
