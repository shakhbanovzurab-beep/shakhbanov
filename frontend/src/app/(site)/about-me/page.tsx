import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";

import { SocialLinks } from "@/features/about/components/SocialLinks";
import {
  PROFILE_NAME,
  PROFILE_NAME_LATIN,
  PROFILE_PHOTO,
  PROFILE_SLUG,
  SOCIAL_LINKS,
  getAboutContent,
} from "@/features/about/lib/profile";
import { getDictionary } from "@/shared/i18n/dictionary";
import { WEBSITE_ID, personId, personNode } from "@/shared/lib/entity";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";
import { SITE_URL, absoluteUrl, alternates, ogImage } from "@/shared/lib/seo";
import { JsonLd } from "@/shared/ui/JsonLd";

/**
 * «Обо мне» — рассказ владельца о себе.
 *
 * Текст лежит в коде, запросов к API нет: рендер стоит одну сборку разметки.
 * Маршрут всё же динамический — как и остальные страницы сайта, он читает
 * одноразовое число политики содержимого из заголовков запроса.
 */

/** Абсолютный адрес портрета: в разметке Schema.org относительных путей нет. */
const PHOTO_URL = new URL(PROFILE_PHOTO.src, SITE_URL).href;

export async function generateMetadata(): Promise<Metadata> {
  const locale = await resolveLocale();
  const content = getAboutContent(locale);

  return {
    title: content.title,
    description: content.lead,
    alternates: alternates("/about-me", locale),
    // `profile` — тип страницы о человеке: Open Graph различает его и обычный
    // `article`, а соцсети рисуют по нему карточку профиля, а не публикации.
    openGraph: {
      type: "profile",
      title: content.title,
      description: content.lead,
      images: [ogImage(locale)],
    },
  };
}

export default async function AboutMePage() {
  const locale = await resolveLocale();
  const content = getAboutContent(locale);
  const t = getDictionary(locale);
  const url = absoluteUrl("/about-me", locale);

  // Сущность человека объявлена один раз на весь сайт и живёт по адресу
  // страницы автора. Здесь она не создаётся заново, а связывается ссылкой:
  // два Person с разными `@id` поисковик считает двумя разными людьми.
  const jsonLd = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "AboutPage",
        "@id": `${url}#about`,
        name: content.title,
        description: content.lead,
        url,
        inLanguage: locale,
        isPartOf: { "@id": WEBSITE_ID },
        mainEntity: { "@id": personId(PROFILE_SLUG) },
        breadcrumb: { "@id": `${url}#breadcrumbs` },
      },
      {
        ...personNode(
          {
            slug: PROFILE_SLUG,
            display_name: PROFILE_NAME,
            bio: content.lead,
            avatar_url: PHOTO_URL,
          },
          SOCIAL_LINKS.map((link) => link.href),
        ),
        // Имя узла остаётся каноническим на всех страницах, а латинская
        // форма объявляется вторым написанием: иначе английская версия
        // выглядела бы описанием другого человека.
        alternateName: PROFILE_NAME_LATIN,
      },
      {
        "@type": "BreadcrumbList",
        "@id": `${url}#breadcrumbs`,
        itemListElement: [
          { "@type": "ListItem", position: 1, name: t.home, item: absoluteUrl("/", locale) },
          { "@type": "ListItem", position: 2, name: content.title, item: url },
        ],
      },
    ],
  };

  return (
    // Не `main`: макет уже завёл его вокруг содержимого страницы, а второй
    // такой же внутри — невалидная вложенность и два ориентира для
    // скринридера вместо одного.
    <div className="mx-auto max-w-[1040px] px-10 pt-16 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />

      <div className="fu grid items-start gap-x-12 gap-y-11 @min-[900px]/app:grid-cols-[300px_1fr]">
        <div className="w-full overflow-hidden rounded-[40px] bg-[var(--color-surface)] @max-[900px]/app:max-w-[240px]">
          <Image
            src={PROFILE_PHOTO.src}
            alt={content.name}
            width={PROFILE_PHOTO.width}
            height={PROFILE_PHOTO.height}
            // Портрет стоит в первом экране и на широких, и на узких: грузим
            // его сразу, иначе он приезжает последним и двигает взгляд.
            priority
            sizes="(max-width: 900px) 240px, 300px"
            // Без `washed`: приглушение уместно на иллюстрациях к материалам,
            // но портрет — это человек, и выцветшим он выглядит хуже, чем
            // просто цветным.
            className="size-full object-cover"
          />
        </div>

        <div>
          <h1 className="m-0 mb-6 text-[clamp(38px,6cqw,64px)] leading-[1.04] tracking-[-0.035em]">
            {content.title}
          </h1>

          {/* Лид и остальные абзацы набираются одинаково — один кегль, одна
              насыщенность, один интерлиньяж. Разный размер соседних абзацев
              читается не как акцент, а как другой шрифт: именно так эту
              страницу и увидели первым делом. Лид отличается только тем, что
              идёт первым и служит описанием страницы в метаданных. */}
          {[content.lead, ...content.paragraphs].map((paragraph) => (
            <p
              key={paragraph}
              className="m-0 mb-5 max-w-[62ch] text-[18px] leading-[1.7] opacity-85"
            >
              {paragraph}
            </p>
          ))}

        </div>

        {/* Профили — одной строкой во всю ширину страницы: подпись слева,
            под портретом, ссылки прижаты к правому краю текста. Колонка
            текста для трёх ссылок узка — в ней Telegram уходил на вторую
            строку. Если не хватает и всей ширины, переносятся сами ссылки,
            оставаясь справа от подписи. На узком экране колонка одна, и
            подпись встаёт над ссылками. */}
        <section className="@min-[900px]/app:col-span-2 @min-[900px]/app:flex @min-[900px]/app:items-center @min-[900px]/app:gap-8">
          <h2 className="m-0 mb-4 shrink-0 text-[20px] tracking-[-0.02em] @min-[900px]/app:mb-0">
            {content.socialsHeading}
          </h2>
          <div className="min-w-0 flex-1 @min-[900px]/app:flex @min-[900px]/app:justify-end">
            <SocialLinks />
          </div>
        </section>

        {/* Страница о человеке обязана вести дальше в блог: без этих ссылок
            она тупик и для читателя, и для обхода. */}
        <nav
          aria-label={content.linksLabel}
          className="flex flex-wrap gap-6 border-t border-[var(--color-divider)] pt-7 text-[15px] font-bold @min-[900px]/app:col-start-2"
        >
          <Link href={localizedPath("/blog", locale)} className="text-[var(--color-accent-700)]">
            {content.allPosts} →
          </Link>
        </nav>
      </div>
    </div>
  );
}
