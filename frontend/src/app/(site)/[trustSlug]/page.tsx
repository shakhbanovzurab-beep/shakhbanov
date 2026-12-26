import type { Metadata } from "next";
import { notFound } from "next/navigation";

import {
  TRUST_LOCALE,
  TRUST_SCHEMA,
  TRUST_SLUGS,
  getTrustPage,
  publishedTrustSlugs,
} from "@/features/trust/lib/pages";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate } from "@/shared/lib/format";
import { resolveLocale } from "@/shared/lib/locale";
import { absoluteUrl, alternates, ogImage } from "@/shared/lib/seo";
import { JsonLd } from "@/shared/ui/JsonLd";

/**
 * Страницы доверия: /about, /contact, /editorial-policy, /corrections.
 *
 * Маршрут динамический, но не всеядный: он отвечает только на четыре слага из
 * `TRUST_SLUGS`, всё остальное — 404. Статические сегменты (`/blog`, `/tag`,
 * `/category`) Next разбирает раньше динамического, поэтому перехватить их
 * этот маршрут не может.
 *
 * Пока у страницы нет текста, она честно отвечает 404 и в карту сайта не
 * попадает. Тексты — за владельцем: см. docs/seo/OWNER-DECISIONS.md, раздел 2.
 */

type PageProps = { params: Promise<{ trustSlug: string }> };

/** Собираются только заполненные страницы: пустых адресов сборка не создаёт. */
export function generateStaticParams(): { trustSlug: string }[] {
  return publishedTrustSlugs().map((slug) => ({ trustSlug: slug }));
}

// Незаполненный слаг обязан давать 404, а не отрисовываться на лету пустым.
export const dynamicParams = true;

/**
 * Отрисовка на запрос, а не на сборке.
 *
 * Этот сегмент ловит все корневые адреса, не попавшие в другие маршруты:
 * `/docs`, `/metrics`, любую опечатку в ссылке. Собранный заранее, он на
 * запросе трогает заголовки — язык и одноразовое число берёт из них общий
 * макет раздела, — и Next считает это переходом «из статики в динамику»,
 * отвечая 500. То есть каждый несуществующий адрес отдавал пятисотку
 * вместо 404. Пока язык был один, заголовок языка не читался, и дефект
 * молчал; второй язык его обнажил.
 */
export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const [{ trustSlug }, locale] = await Promise.all([params, resolveLocale()]);
  const page = locale === TRUST_LOCALE ? getTrustPage(trustSlug) : undefined;
  if (!page) return { title: getDictionary(locale).notFound, robots: { index: false } };

  return {
    title: page.title,
    description: page.lead,
    alternates: alternates(`/${page.slug}`, locale, [TRUST_LOCALE]),
    openGraph: { title: page.title, description: page.lead, type: "article", images: [ogImage(locale)] },
  };
}

export default async function TrustPage({ params }: PageProps) {
  const [{ trustSlug }, locale] = await Promise.all([params, resolveLocale()]);
  // Слаг не из списка — не наш маршрут: 404 до всякой работы.
  if (!TRUST_SLUGS.includes(trustSlug as (typeof TRUST_SLUGS)[number])) notFound();
  // Русский текст под английским адресом — дубль и ложный язык: 404 (D-05).
  const page = locale === TRUST_LOCALE ? getTrustPage(trustSlug) : undefined;
  if (!page) notFound();

  const url = absoluteUrl(`/${page.slug}`, locale);
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": TRUST_SCHEMA[page.slug],
    name: page.title,
    description: page.lead,
    url,
    dateModified: page.updated,
  };

  return (
    <main className="mx-auto max-w-[820px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={[jsonLd]} />
      <h1 className="m-0 mb-4 text-[clamp(34px,4vw,56px)] tracking-[-0.03em]">{page.title}</h1>
      <p className="mb-2 max-w-[62ch] text-[17px] leading-[1.6] opacity-74">{page.lead}</p>
      <p className="mb-10 text-[13px] opacity-55">{formatDate(page.updated, locale)}</p>

      {page.sections.map((section) => (
        <section key={section.heading} className="mb-8">
          <h2 className="m-0 mb-3 text-[22px] tracking-[-0.02em]">{section.heading}</h2>
          {section.paragraphs.map((text) => (
            <p key={text} className="mb-3 text-[16px] leading-[1.7] opacity-80">
              {text}
            </p>
          ))}
        </section>
      ))}
    </main>
  );
}
