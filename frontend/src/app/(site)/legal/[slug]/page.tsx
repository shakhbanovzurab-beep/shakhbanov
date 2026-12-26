import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { profileName } from "@/features/about/lib/profile";
import { getLegalDocument } from "@/features/legal/lib/documents";
import { LEGAL_LOCALE, LEGAL_SLUGS } from "@/features/legal/lib/model";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate } from "@/shared/lib/format";
import { parseSiteUrl } from "@/shared/lib/json-ld";
import { JsonLd } from "@/shared/ui/JsonLd";
import { resolveLocale } from "@/shared/lib/locale";
import { ogImage } from "@/shared/lib/seo";

const SITE_URL = parseSiteUrl(process.env.NEXT_PUBLIC_SITE_URL, "https://shakhbanov.org");

type PageProps = { params: Promise<{ slug: string }> };

/** Документы статичны: адреса известны заранее и собираются на сборке. */
export function generateStaticParams(): { slug: string }[] {
  return LEGAL_SLUGS.map((slug) => ({ slug }));
}

/**
 * Документ под чужим языком — не документ (D-05, T-60).
 *
 * У юридических документов одна редакция — русская, и перевода нет
 * намеренно: юридическую силу имеет текст, а не его пересказ. Английская
 * оболочка вокруг русского текста была бы дублем и ложным сигналом языка,
 * поэтому `/en/legal/*` отвечает 404, а английские страницы ссылаются прямо
 * на русский адрес с `hreflang="ru"` (см. `LegalLink`).
 */
function documentFor(slug: string, locale: Locale) {
  return locale === LEGAL_LOCALE ? getLegalDocument(slug) : undefined;
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const [{ slug }, locale] = await Promise.all([params, resolveLocale()]);
  const document = documentFor(slug, locale);
  if (!document) return { title: getDictionary(locale).notFound, robots: { index: false } };

  return {
    title: document.title,
    description: document.lead,
    alternates: { canonical: `/legal/${document.slug}` },
    openGraph: { title: document.title, description: document.lead, type: "article", images: [ogImage(locale)] },
  };
}

export default async function LegalPage({ params }: PageProps) {
  const [{ slug }, locale] = await Promise.all([params, resolveLocale()]);
  const document = documentFor(slug, locale);
  if (!document) notFound();

  const t = getDictionary(locale);
  const url = new URL(`/legal/${document.slug}`, SITE_URL).href;
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "WebPage",
    name: document.title,
    description: document.lead,
    url,
    inLanguage: LEGAL_LOCALE,
    dateModified: document.updated,
    isPartOf: { "@type": "WebSite", name: "shakhbanov.org", url: SITE_URL.href },
    publisher: { "@type": "Person", name: profileName(locale), url: SITE_URL.href },
  };

  return (
    <main className="mx-auto max-w-[760px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />

      <p className="mb-4 text-[12px] tracking-[0.2em] uppercase opacity-64">
        {t.legalUpdated} {formatDate(document.updated, locale)}
      </p>
      <h1 className="m-0 mb-4 text-[clamp(30px,6cqw,46px)] leading-[1.06] tracking-[-0.035em]">
        {document.title}
      </h1>
      <p className="m-0 mb-9 text-[18px] leading-[1.6] opacity-74">{document.lead}</p>

      <div className="flex flex-col gap-8">
        {document.sections.map((section) => (
          <section key={section.heading}>
            <h2 className="m-0 mb-3 text-[20px] leading-[1.3] tracking-[-0.02em]">
              {section.heading}
            </h2>
            {section.paragraphs.map((paragraph) => (
              <p key={paragraph} className="m-0 mb-3 text-[16px] leading-[1.7] opacity-84">
                {paragraph}
              </p>
            ))}
          </section>
        ))}
      </div>
    </main>
  );
}
