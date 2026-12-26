import type { Metadata } from "next";

import { AskLeoButton } from "@/features/feedback/components/AskLeoButton";
import { FeedbackForm } from "@/features/feedback/components/FeedbackForm";
import { getDictionary } from "@/shared/i18n/dictionary";
import { WEBSITE_ID } from "@/shared/lib/entity";
import { captchaSiteKey } from "@/shared/lib/captcha";
import { resolveLocale } from "@/shared/lib/locale";
import { absoluteUrl, alternates, ogImage } from "@/shared/lib/seo";
import { JsonLd } from "@/shared/ui/JsonLd";

/**
 * «Есть вопрос» — форма связи с автором.
 *
 * Страница серверная, клиентской остаётся только форма: всё остальное здесь —
 * текст и разметка, и отдавать их браузеру кодом значило бы платить за них
 * дважды.
 */

export async function generateMetadata(): Promise<Metadata> {
  const locale = await resolveLocale();
  const t = getDictionary(locale);

  return {
    title: t.feedbackTitle,
    description: t.feedbackLead,
    alternates: alternates("/feedback", locale),
    openGraph: {
      type: "website",
      title: t.feedbackTitle,
      description: t.feedbackLead,
      images: [ogImage(locale)],
    },
  };
}

export default async function FeedbackPage() {
  const locale = await resolveLocale();
  const t = getDictionary(locale);
  const url = absoluteUrl("/feedback", locale);

  const jsonLd = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "ContactPage",
        "@id": `${url}#contact`,
        name: t.feedbackTitle,
        description: t.feedbackLead,
        url,
        inLanguage: locale,
        isPartOf: { "@id": WEBSITE_ID },
        breadcrumb: { "@id": `${url}#breadcrumbs` },
      },
      {
        "@type": "BreadcrumbList",
        "@id": `${url}#breadcrumbs`,
        itemListElement: [
          { "@type": "ListItem", position: 1, name: t.home, item: absoluteUrl("/", locale) },
          { "@type": "ListItem", position: 2, name: t.feedbackTitle, item: url },
        ],
      },
    ],
  };

  return (
    // Не `main`: макет уже завёл его вокруг содержимого страницы.
    <div className="mx-auto max-w-[760px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />

      <p className="mb-4 text-[12px] tracking-[0.2em] uppercase opacity-64">{t.feedbackLink}</p>
      <h1 className="m-0 mb-4 text-[clamp(30px,6cqw,46px)] leading-[1.06] tracking-[-0.035em]">
        {t.feedbackTitle}
      </h1>
      <p className="m-0 mb-9 max-w-[56ch] text-[18px] leading-[1.6] opacity-74">{t.feedbackLead}</p>

      <FeedbackForm locale={locale} captchaSiteKey={captchaSiteKey()} />

      <div className="mt-12 border-t border-[var(--color-divider)] pt-8">
        <p className="m-0 mb-4 max-w-[52ch] text-[15px] leading-[1.6] opacity-70">
          {t.feedbackAskLeoNote}
        </p>
        <AskLeoButton locale={locale} />
      </div>
    </div>
  );
}
