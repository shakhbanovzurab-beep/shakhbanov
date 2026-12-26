import type { Locale } from "@/shared/api/types";

import { ArticleWidget } from "@/features/posts/components/ArticleWidget";

import { PySparkWorkspace, PythonWorkspace, SqlWorkspace } from "../workspaces";

import { ToolSection } from "./ToolSection";

/**
 * Пуск и Пульт — два блока «один кусок кода».
 *
 * Стоят рядом намеренно: снаружи они похожи, а различаются тем, что
 * читатель может сделать с кодом. Пуск рисуется тем же виджетом, что и
 * ограда ` ```python run ` в статье, — через реестр статьи, а не напрямую,
 * чтобы витрина показывала ровно то, что увидит читатель.
 */

const PUSK_PYTHON = `prices = [1290, 450, 780, 2340]
print("средний чек:", round(sum(prices) / len(prices), 2))`;

const PUSK_SQL = `SELECT rating, count(*) AS films
FROM film
GROUP BY rating
ORDER BY films DESC`;

export function ShowcaseRunners({ locale }: { locale: Locale }) {
  return (
    <>
      <ToolSection
        id="pusk"
        code="Пуск"
        kind="блок кода с кнопкой · Python и SQL"
        about="Код автора, который читатель только запускает: убедиться, что пример из текста работает. Править нельзя, набора данных нет. PySpark не умеет."
      >
        <ArticleWidget name="runnable-code" props={{ lang: "python", code: PUSK_PYTHON }} locale={locale} />
        <ArticleWidget name="runnable-code" props={{ lang: "sql", code: PUSK_SQL }} locale={locale} />
      </ToolSection>

      <ToolSection
        id="pult-arhiv"
        code="Пульт на Архиве"
        kind="консоль · SQL"
        about="Один редактор и вывод под ним, схема набора под рукой. Читатель меняет запрос и перезапускает. Архив — SQL на учебном PostgreSQL, единственный исполнитель, который видит данные напрямую."
      >
        <SqlWorkspace locale={locale} title="Пульт на Архиве" />
      </ToolSection>

      <ToolSection
        id="pult-udav"
        code="Пульт на Удаве"
        kind="консоль · Python"
        about="Та же консоль на Python. Удав — настоящий CPython в контейнере без сети: numpy, pandas, matplotlib, plotly. Данных сам не видит."
      >
        <PythonWorkspace locale={locale} title="Пульт на Удаве" />
      </ToolSection>

      <ToolSection
        id="pult-iskra"
        code="Пульт на Искре"
        kind="консоль · PySpark"
        about="Та же консоль на PySpark. Искра — Spark на одном ядре в своём контейнере, читает озеро lab-lake."
      >
        <PySparkWorkspace locale={locale} title="Пульт на Искре" />
      </ToolSection>
    </>
  );
}
