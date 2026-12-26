import Image from "next/image";
import Link from "next/link";

import { ViewerBadge } from "@/features/auth/components/ViewerBadge";
import { LocaleToggle } from "@/features/analytics/components/LocaleToggle";
import { ThemeToggle } from "@/features/analytics/components/ThemeToggle";
import { SearchTrigger } from "@/features/search/components/SearchTrigger";
import { ShortcutHint } from "@/features/search/components/ShortcutHint";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";
import { IS_MULTILINGUAL } from "@/shared/lib/locales";

/**
 * Пункты навигации и их порядок — из прототипа сайта.
 *
 * Один список на обе ширины: на ≤900px он превращается в ленту чипов под
 * шапкой, но разделы там те же, что и на десктопе.
 */
const NAV = [
  { key: "home", href: "/" },
  { key: "articles", href: "/blog" },
  { key: "projects", href: "/projects" },
  { key: "aboutMe", href: "/about-me" },
] as const;

export function SiteHeader({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const path = (href: string) => localizedPath(href, locale);

  return (
    <header className="border-b border-[var(--color-divider)] bg-[color-mix(in_srgb,var(--color-bg)_82%,transparent)] backdrop-blur-[14px]">
      {/* Поля 40px, на ≤900px — 20px, на ≤760px — 16px с уменьшенным gap. */}
      <div className="relative mx-auto flex max-w-[1320px] items-center gap-[18px] px-10 py-3.5 @max-[900px]/app:px-5 @max-[760px]/app:gap-2.5 @max-[760px]/app:px-4">
        <Link href={path("/")} className="flex flex-none items-center gap-2.5">
          <Image
            src="/logo.svg"
            alt="shakhbanov.org"
            width={28}
            height={28}
            priority
            className="logo-mark block size-7"
          />
          <span className="font-[family-name:var(--font-heading)] text-[16px] tracking-[-0.02em]">
            shakhbanov
          </span>
        </Link>

        <nav
          aria-label={t.navPrimary}
          className="ml-3.5 flex flex-none gap-[22px] whitespace-nowrap @max-[900px]/app:hidden"
        >
          {NAV.map((item) => (
            <Link
              key={item.key}
              href={path(item.href)}
              className="text-[16px] font-bold opacity-70 transition-opacity hover:opacity-100"
            >
              {t[item.key]}
            </Link>
          ))}
        </nav>

        <div className="flex-1" />

        {/* Поле поиска целиком уходит на ≤760px, подпись и ⌘K — уже на ≤900px.
            Клик по нему открывает командную палитру, а не уводит на страницу. */}
        <SearchTrigger
          href={path("/search")}
          className="flex h-[34px] min-w-[120px] flex-[0_1_340px] items-center gap-2.5 rounded-[10px] border border-[var(--color-divider)] px-3 transition-colors hover:border-[color-mix(in_srgb,var(--color-text)_28%,transparent)] @max-[760px]/app:hidden"
        >
          <svg
            aria-hidden
            width="17"
            height="17"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            className="flex-none opacity-65"
          >
            <circle cx="11" cy="11" r="6.5" />
            <path d="M15.8 15.8L20 20" />
          </svg>
          <span className="flex-1 truncate text-[14px] font-medium opacity-70 @max-[900px]/app:hidden">
            {t.searchAll}
          </span>
          {/* Подсказка — две клавиатурные плашки: так она читается как
              сочетание клавиш, а не как часть подписи поля. */}
          <ShortcutHint className="@max-[900px]/app:hidden" />
        </SearchTrigger>

        {/* Язык и тема — одна сегментированная капсула 34px с волосяным
            разделителем. Порознь они читались как три разные формы подряд:
            пилюля, скруглённый квадрат и круг.

            Переключатель языка появляется только когда языков больше одного.
            Пока включён один, он вёл на /en, которого нет: middleware не
            разбирает префикс при единственной локали, и читатель, нажавший
            EN, попадал на 404. Переключатель, ломающий страницу, хуже
            отсутствующего. Как только английский включат настройкой, он
            вернётся сам. */}
        <div className="flex h-[34px] flex-none items-center rounded-full bg-[var(--color-surface)] p-[3px]">
          {IS_MULTILINGUAL ? (
            <>
              <LocaleToggle locale={locale} unavailableLabel={t.noTranslation} />
              <span aria-hidden className="mx-[3px] h-4 w-px bg-[var(--color-divider)]" />
            </>
          ) : null}
          <ThemeToggle label={t.switchTheme} />
        </div>

        <ViewerBadge locale={locale} />
      </div>

      {/* Мобильная лента разделов: чипы 6px/13px на поверхности, прокрутка вбок. */}
      <nav
        aria-label={t.navMobile}
        className="hidden gap-2 overflow-x-auto px-5 pb-3 @max-[900px]/app:flex"
      >
        {NAV.map((item) => (
          <Link
            key={item.key}
            href={path(item.href)}
            className="rounded-full bg-[var(--color-surface)] px-[13px] py-1.5 text-[14px] font-bold whitespace-nowrap"
          >
            {t[item.key]}
          </Link>
        ))}
      </nav>
    </header>
  );
}
