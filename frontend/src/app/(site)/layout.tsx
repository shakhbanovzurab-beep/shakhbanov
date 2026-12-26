import type { Metadata, Viewport } from "next";

import { profileName } from "@/features/about/lib/profile";
import { LeoPanel } from "@/features/leo/components/LeoPanel";
import { ConsentProvider } from "@/features/legal/components/ConsentProvider";
import { CookieConsent } from "@/features/legal/components/CookieConsent";
import { siteTrackers } from "@/features/legal/lib/tracker-config";
import { LeoProvider } from "@/features/leo/components/LeoProvider";
import { ReadingProgressBar } from "@/features/posts/components/ReadingProgressBar";
import { CommandPalette } from "@/features/search/components/CommandPalette";
import { ThemeScript } from "@/features/analytics/components/ThemeScript";
import { SiteFooter } from "@/shared/ui/SiteFooter";
import { ScrollTopButton } from "@/shared/ui/ScrollTopButton";
import { SiteHeader } from "@/shared/ui/SiteHeader";
import { Toaster } from "@/shared/ui/Toaster";
import { StickyHeader } from "@/shared/ui/StickyHeader";
import { parseSiteUrl } from "@/shared/lib/json-ld";
import { TITLE_SUFFIX } from "@/shared/lib/seo";
import { getDictionary } from "@/shared/i18n/dictionary";
import { fontVariables } from "@/shared/lib/fonts";
import { resolveLocale } from "@/shared/lib/locale";
import { IS_MULTILINGUAL } from "@/shared/lib/locales";

import "../globals.css";

const SITE_URL = parseSiteUrl(
  process.env.NEXT_PUBLIC_SITE_URL,
  "https://shakhbanov.org",
);

const SITE_META = {
  ru: {
    title: "Зураб Шахбанов — разборы, код и проверка гипотез",
    description:
      "Разбираю статьи, пишу код и проверяю гипотезы на своих данных. " +
      "Статистика, временные ряды, инференс в проде.",
    ogLocale: "ru_RU",
    alternate: "en_GB",
  },
  en: {
    title: "Zurab Shakhbanov — papers taken apart, code, tested hypotheses",
    description:
      "I take papers apart, write code and test hypotheses on my own data. " +
      "Statistics, time series, inference in production.",
    ogLocale: "en_GB",
    alternate: "ru_RU",
  },
} as const;

/**
 * Метаданные сайта зависят от языка, поэтому собираются на запрос.
 * Статический объект отдавал бы русский заголовок английской версии.
 */
export async function generateMetadata(): Promise<Metadata> {
  const locale = await resolveLocale();
  const meta = SITE_META[locale];

  // Макет намеренно не объявляет canonical. Метаданные Next наследуются:
  // заданный здесь canonical="/" доставался каждой странице, которая не
  // переопределила блок alternates, — и /search, /auth и страница 404
  // объявляли каноническим адресом главную. Вместе с их же noindex это
  // противоречивая пара сигналов: canonical просит склеить страницу с
  // главной, noindex — не индексировать; при склейке noindex рискует
  // достаться цели. Каждая индексируемая страница объявляет canonical сама.
  return {
    metadataBase: SITE_URL,
    title: { default: meta.title, template: `%s${TITLE_SUFFIX}` },
    description: meta.description,
    authors: [{ name: profileName(locale), url: SITE_URL.href }],
    // Safari на iPhone сам превращает похожие на телефон, дату или адрес
    // строки в ссылки — ещё до гидратации. Разметка расходится с серверной,
    // React перерисовывает корень заново и при этом снимает с <html> все
    // атрибуты, в том числе тему: страница тёмная по системе, а тумблер
    // стоит на светлой. Ссылки здесь ставит автор, а не браузер.
    formatDetection: { telephone: false, date: false, address: false, email: false, url: false },
    openGraph: {
      type: "website",
      siteName: "shakhbanov.org",
      title: meta.title,
      description: meta.description,
      locale: meta.ogLocale,
      ...(IS_MULTILINGUAL ? { alternateLocale: [meta.alternate] } : {}),
    },
    twitter: { card: "summary_large_image" },
  };
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf9f7" },
    { media: "(prefers-color-scheme: dark)", color: "#191817" },
  ],
};

export default async function RootLayout({
  children,
  modal,
}: {
  children: React.ReactNode;
  /** Слот `@modal`: окно входа поверх страницы при клиентском переходе. */
  modal: React.ReactNode;
}) {
  // Пользователь больше не запрашивается на сервере: см. `useViewer`.
  // Из-за него весь макет `(site)` был динамическим, а с ним и каждая
  // страница сайта.
  // Независимые операции идут вместе: последовательные await сложили бы их
  // задержки, а зависимости между ними нет.
  const locale = await resolveLocale();
  const t = getDictionary(locale);

  return (
    <html lang={locale} className={fontVariables} suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="min-h-dvh">
        <a
          href="#content"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-[var(--color-text)] focus:px-4 focus:py-2 focus:text-[var(--color-bg)]"
        >
          {t.skipToContent}
        </a>
        <Toaster closeLabel={t.toastClose}>
          {/* Согласие на необязательные cookie: снаружи всего, что может
              спросить о нём, — плашки, подвала и загрузчика счётчиков. */}
          <ConsentProvider config={siteTrackers()}>
          <LeoProvider locale={locale}>
            <ReadingProgressBar />
            {/* Колонка во всю высоту окна: содержимое растягивается, подвал
              прижат к низу. Без этого на короткой странице — профиле без
              публикаций, пустом поиске, 404 — подвал вставал сразу за
              содержимым, а под ним оставалась полоса пустого фона: подвал,
              висящий посреди экрана, читается как обрыв страницы. */}
            <div className="app flex min-h-dvh flex-col">
              <StickyHeader>
                <SiteHeader locale={locale} />
              </StickyHeader>
              <main id="content" className="flex-1">
                {children}
              </main>
              <SiteFooter locale={locale} />
            </div>
            <ScrollTopButton label={t.toTop} />
            {/* Снаружи `.app` намеренно, как и остальные фиксированные
              слои: container-type делает `.app` содержащим блоком для
              position:fixed, и внутри плашка считала бы низ от высоты
              документа, а не от окна. */}
            <CookieConsent locale={locale} />
            {modal}
            <CommandPalette
              locale={locale}
              labels={{
                hint: t.paletteHint,
                articles: t.articles,
                actions: t.actions,
                sections: t.sections,
                switchTheme: t.switchTheme,
                openSearch: t.openSearch,
                close: t.close,
              }}
            />
            <LeoPanel locale={locale} />
          </LeoProvider>
          </ConsentProvider>
        </Toaster>
      </body>
    </html>
  );
}
