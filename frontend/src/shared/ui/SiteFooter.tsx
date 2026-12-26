import Link from "next/link";

import { LegalFooter } from "@/features/legal/components/LegalFooter";
import { TRUST_LOCALE, getTrustPage, publishedTrustSlugs } from "@/features/trust/lib/pages";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

const LINK = "underline-offset-[3px] transition-opacity hover:underline hover:opacity-100";

/**
 * Подвал: имя сайта заголовочным шрифтом слева и короткий ряд ссылок справа —
 * как в макете, — а под тонкой чертой ярус документов и оператора.
 *
 * В одну строку с документами он не помещался: семь обязательных ссылок
 * растягивали ряд на два экрана, и «Есть вопрос» тонул среди согласий.
 * Ярусы разводят то, ради чего читатель приходит вниз страницы, и то, что
 * сайт обязан там держать.
 */
export function SiteFooter({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const path = (href: string) => localizedPath(href, locale);

  // Навигация по разделам живёт в шапке, и дублировать её внизу незачем:
  // верхний ярус отвечает за то, чего в шапке нет, — способ написать автору,
  // способ поддержать проект, страницы доверия и фид.
  //
  // Страницы доверия появляются здесь сами, как только у них есть текст.
  // Пока текста нет, ссылки нет: страница доверия, ведущая в 404, подрывает
  // ровно то доверие, ради которого заведена. Текст у них русский, поэтому
  // на другом языке их нет ни в подвале, ни по адресу.
  const pages = [
    { key: "feedback", href: path("/feedback"), label: t.feedbackLink },
    // Своя форма поддержки: сумма и почта собираются на сайте, к банку
    // читатель уходит только за вводом карты.
    { key: "support", href: path("/support"), label: t.supportProject },
    ...(locale === TRUST_LOCALE ? publishedTrustSlugs() : []).map((slug) => ({
      key: slug,
      href: path(`/${slug}`),
      label: getTrustPage(slug)?.title ?? slug,
    })),
  ];

  // Нижний отступ выше верхнего не для красоты: у края окна висят кнопки
  // «наверх» и Leo, и без запаса они закрывали бы строку оператора.
  return (
    <footer className="border-t border-[var(--color-divider)] px-10 pt-10 pb-[104px] @max-[900px]/app:px-5 @max-[900px]/app:pb-[96px]">
      <div className="mx-auto max-w-[1320px]">
        <div className="grid items-center gap-x-6 gap-y-4 @min-[900px]/app:grid-cols-[1fr_auto]">
          <p className="m-0 font-[family-name:var(--font-heading)] text-[22px] tracking-[-0.02em]">
            shakhbanov.org
          </p>
          <nav aria-label={t.footerNav} className="flex flex-wrap gap-x-[22px] gap-y-2 text-[14px]">
            {pages.map((page) => (
              <Link key={page.key} href={page.href} className={`opacity-80 ${LINK}`}>
                {page.label}
              </Link>
            ))}
            {/* Фид объявлен и в метаданных, но объявление видит только
                читалка. Человеку нужна ссылка, на которую можно нажать. */}
            <a href={`/rss.xml?locale=${locale}`} className={`opacity-80 ${LINK}`}>
              RSS
            </a>
          </nav>
        </div>
        <LegalFooter locale={locale} />
      </div>
    </footer>
  );
}
