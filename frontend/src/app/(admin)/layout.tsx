import type { Metadata, Viewport } from "next";

import { ThemeScript } from "@/features/analytics/components/ThemeScript";
import { fontVariables } from "@/shared/lib/fonts";
import { resolveLocale } from "@/shared/lib/locale";

import "../globals.css";

/**
 * Корневой макет админки.
 *
 * Отдельный от публичного: в прототипе админка — самостоятельный экран без
 * шапки сайта, подвала, палитры ⌘K и виджета Leo. Группы маршрутов дают
 * каждому разделу свой <html>, поэтому лишняя обвязка сюда не попадает.
 */
export const metadata: Metadata = {
  title: "Админка",
  robots: { index: false, follow: false, nocache: true },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf9f7" },
    { media: "(prefers-color-scheme: dark)", color: "#191817" },
  ],
};

export default async function AdminRootLayout({ children }: { children: React.ReactNode }) {
  const locale = await resolveLocale();

  return (
    <html lang={locale} className={fontVariables} suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
