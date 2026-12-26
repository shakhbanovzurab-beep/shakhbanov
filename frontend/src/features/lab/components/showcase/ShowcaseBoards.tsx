import type { Locale } from "@/shared/api/types";

import { ArticleWidget } from "@/features/posts/components/ArticleWidget";

import { ToolSection } from "./ToolSection";

/**
 * Доски — по одной из каждого семейства.
 *
 * Все три десятка подряд превратили бы витрину в ленту картинок, а различать
 * нужно семейство, а не каждую доску: внутри семейства они делят статью,
 * расчёты и вид. Конкретная доска зовётся по имени виджета — «Доска
 * `lr-svd`», поэтому имя стоит подписью над каждой.
 */

const BOARDS = [
  { name: "lr-squares", family: "lr-* · линейная регрессия" },
  { name: "knn-board", family: "knn-* · k ближайших соседей" },
  { name: "gd-landscape", family: "gd-* · градиентный спуск" },
  { name: "metrics-confusion", family: "metrics-* · метрики" },
  { name: "studio-take", family: "studio-* · понятие вектора" },
] as const;

export function ShowcaseBoards({ locale }: { locale: Locale }) {
  return (
    <ToolSection
      id="doska"
      code="Доска"
      kind="рисующий виджет · без кода"
      about="Читатель тянет ползунок или точку — картинка пересчитывается. Код не исполняется вовсе, всё считает браузер. Каждая доска принадлежит своей статье."
    >
      {BOARDS.map(({ name, family }) => (
        <figure key={name} className="mt-8 mb-0">
          <figcaption className="mb-2 text-[13px] opacity-70">
            Доска <code>{name}</code> — семейство {family}
          </figcaption>
          <ArticleWidget name={name} props={{}} locale={locale} />
        </figure>
      ))}
    </ToolSection>
  );
}
