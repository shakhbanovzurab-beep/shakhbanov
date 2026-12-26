import type { Metadata } from "next";

import { PROFILE_SLUG } from "@/features/about/lib/profile";
import { fetchProjects } from "@/features/projects/api/queries";
import { ProjectCard } from "@/features/projects/components/ProjectCard";
import { getProjectsContent } from "@/features/projects/lib/projects";
import { getDictionary } from "@/shared/i18n/dictionary";
import { WEBSITE_ID, personId } from "@/shared/lib/entity";
import { resolveLocale } from "@/shared/lib/locale";
import { SITE_URL, absoluteUrl, alternates, ogImage } from "@/shared/lib/seo";
import { JsonLd } from "@/shared/ui/JsonLd";

/**
 * «Проекты» — витрина того, что автор довёл до работающего продукта.
 *
 * Список приезжает из API и правится из админки: раньше он лежал константой
 * в этом же слайсе, и добавление проекта требовало сборки и выкатки — то
 * есть автор не мог опубликовать свою же работу без разработчика.
 */

/**
 * Сколько карточек стоит в ряду на широком экране.
 *
 * Три — по требованию макета. Число объявлено здесь же, чтобы верхний ряд
 * знал, каким логотипам грузиться сразу, и не расходился с сеткой при первой
 * же правке.
 */
const PER_ROW = 3;

export async function generateMetadata(): Promise<Metadata> {
  const locale = await resolveLocale();
  const content = getProjectsContent(locale);

  return {
    title: content.title,
    description: content.lead,
    alternates: alternates("/projects", locale),
    openGraph: {
      type: "website",
      title: content.title,
      description: content.lead,
      images: [ogImage(locale)],
    },
  };
}

export default async function ProjectsPage() {
  const locale = await resolveLocale();
  const projects = await fetchProjects(locale);
  const content = getProjectsContent(locale);
  const t = getDictionary(locale);
  const url = absoluteUrl("/projects", locale);

  // Каждый проект объявлен как `SoftwareApplication` со своим адресом:
  // поисковик связывает витрину с сайтом проекта, а не считает описание
  // содержимым этой страницы. Автор указан ссылкой на уже существующий узел
  // Person — второй Person с другим `@id` был бы другим человеком.
  const jsonLd = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "CollectionPage",
        "@id": `${url}#projects`,
        name: content.title,
        description: content.lead,
        url,
        inLanguage: locale,
        isPartOf: { "@id": WEBSITE_ID },
        breadcrumb: { "@id": `${url}#breadcrumbs` },
        mainEntity: { "@id": `${url}#list` },
      },
      {
        "@type": "ItemList",
        "@id": `${url}#list`,
        name: content.title,
        numberOfItems: projects.length,
        itemListElement: projects.map((project, index) => ({
          "@type": "ListItem",
          position: index + 1,
          item: {
            "@type": "SoftwareApplication",
            "@id": `${project.href}#software`,
            name: project.name,
            description: project.summary,
            url: project.href,
            applicationCategory: "BusinessApplication",
            // Логотип из статики фронтенда приводится к абсолютному адресу,
            // логотип из хранилища уже абсолютный: `URL` со вторым доводом
            // оставляет такой адрес как есть.
            image: new URL(project.logo_url, SITE_URL).href,
            author: { "@id": personId(PROFILE_SLUG) },
          },
        })),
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
    <div className="mx-auto max-w-[1320px] px-10 pt-16 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />

      <div className="fu">
        <h1 className="m-0 mb-6 text-[clamp(38px,6cqw,64px)] leading-[1.04] tracking-[-0.035em]">
          {content.title}
        </h1>

        <p className="m-0 mb-12 max-w-[62ch] text-[18px] leading-[1.7] opacity-85">
          {content.lead}
        </p>

        {projects.length > 0 ? (
          <ul
            aria-label={content.listLabel}
            className="m-0 grid list-none gap-[26px] p-0 @min-[760px]/app:grid-cols-2 @min-[900px]/app:grid-cols-3"
          >
            {projects.map((project, index) => (
              <li key={project.id} className="m-0">
                <ProjectCard
                  project={project}
                  content={content}
                  priority={index < PER_ROW}
                />
              </li>
            ))}
          </ul>
        ) : (
          <p className="m-0 text-[18px] opacity-70">{content.empty}</p>
        )}
      </div>
    </div>
  );
}
