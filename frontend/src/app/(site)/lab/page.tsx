import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { LabApiProvider } from "@/features/lab/api/LabApiProvider";
import { LabGate } from "@/features/lab/components/showcase/LabGate";
import { ShowcaseBoards } from "@/features/lab/components/showcase/ShowcaseBoards";
import {
  ShowcaseExecutors,
  ShowcaseLeo,
  ShowcasePipeline,
} from "@/features/lab/components/showcase/ShowcaseCards";
import { ShowcaseExercises } from "@/features/lab/components/showcase/ShowcaseExercises";
import { ShowcaseNotebooks } from "@/features/lab/components/showcase/ShowcaseNotebooks";
import { ShowcaseRunners } from "@/features/lab/components/showcase/ShowcaseRunners";
import { isUnlocked } from "@/features/lab/lib/gate";
import type { ExerciseDefinition } from "@/features/lab/types";
import { apiFetchOptional } from "@/shared/api/client";
import { resolveLocale } from "@/shared/lib/locale";

/**
 * Витрина инструментов: каждый блок лаборатории и статьи с его кодовым именем.
 *
 * Имена и правила их сложения — `docs/guides/tools.md`; здесь то же самое, но
 * вживую: имя над блоком, а под ним сам блок, который работает. Страница
 * рабочая, а не материал, поэтому закрыта паролем (`features/lab/lib/gate.ts`)
 * и от индекса — `noindex, nofollow`, без `Disallow` в robots (D-11, T-30):
 * в карте сайта её нет, ссылок на неё с сайта нет.
 */

/**
 * Отрисовка на запрос: политика содержимого разрешает скрипты по
 * одноразовому числу, а у заранее собранной страницы его нет — блоки
 * рисуются, но не отвечают ни на одно нажатие. Замок на куке требует того же.
 */
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Лаборатория",
  description: "Витрина инструментов сайта с их кодовыми именами.",
  robots: { index: false, follow: false },
};

/** Условия заданий — из базы. Нет базы — витрина без Зачётов, а не ошибка. */
async function exercises(): Promise<Map<string, ExerciseDefinition>> {
  const found = await apiFetchOptional<ExerciseDefinition[]>("/lab/exercises", {
    revalidate: 300,
  });
  return new Map((found ?? []).map((item) => [item.id, item]));
}

const CONTENTS = [
  ["pusk", "Пуск"],
  ["pult-arhiv", "Пульт"],
  ["tetrad-udav", "Тетрадь"],
  ["most", "Мост"],
  ["zachet-sql-films-per-rating", "Зачёт"],
  ["doska", "Доска"],
  ["ispolniteli", "Удав, Архив, Искра, Макет, Полка"],
  ["leo", "Лео"],
  ["vypusk", "Типография, Диктор, Глашатай, Гонец, КПП, Отгрузка"],
] as const;

type LabPageProps = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function LabPage({ searchParams }: LabPageProps) {
  // Витрина написана по-русски и перевода не имеет: под `/en` её нет (D-05).
  const locale = await resolveLocale();
  if (locale !== "ru") notFound();
  if (!(await isUnlocked())) {
    return <LabGate failed={(await searchParams).error === "1"} />;
  }

  const catalogue = await exercises();

  return (
    <main className="mx-auto max-w-[860px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <LabApiProvider>
        <h1 className="m-0 mb-6 font-[family-name:var(--font-heading)] text-[40px] leading-[1.1]">
          Инструменты
        </h1>
        <article className="art-body">

          <p>
            Каждый инструмент сайта с его кодовым именем. Имена складываются:
            сначала форма блока, потом исполнитель — <strong>Пульт на Архиве</strong>{" "}
            это консоль SQL, <strong>Тетрадь на Удаве</strong> — блокнот на Python,{" "}
            <strong>Зачёт на Искре</strong> — задание по PySpark. Полная таблица —{" "}
            <code>docs/guides/tools.md</code>.
          </p>

          <nav aria-label="Инструменты на странице">
            <ul>
              {CONTENTS.map(([anchor, title]) => (
                <li key={anchor}>
                  <a href={`#${anchor}`}>{title}</a>
                </li>
              ))}
            </ul>
          </nav>

          <h2>Блоки в статье</h2>
          <ShowcaseRunners locale={locale} />
          <ShowcaseNotebooks locale={locale} />
          <ShowcaseExercises locale={locale} catalogue={catalogue} />
          <ShowcaseBoards locale={locale} />

          <h2 className="mt-20">Остальное</h2>
          <ShowcaseExecutors />
          <ShowcaseLeo />
          <ShowcasePipeline />
        </article>
      </LabApiProvider>
    </main>
  );
}
