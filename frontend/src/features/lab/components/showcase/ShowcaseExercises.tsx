import type { Locale } from "@/shared/api/types";

import type { ExerciseDefinition } from "../../types";
import { Exercise } from "../Exercise";

import { ToolSection } from "./ToolSection";

/**
 * Зачёт на каждом исполнителе.
 *
 * Условия приезжают из базы, а не из копии в коде: копия разошлась бы с
 * базой при первой правке. Нет задания в базе — нет и раздела, вместо него
 * короткая пометка, чтобы пропажа была видна, а не тиха.
 */

const ZACHET = [
  { id: "sql-films-per-rating", code: "Зачёт на Архиве", kind: "задание · SQL" },
  { id: "py-basket-stats", code: "Зачёт на Удаве", kind: "задание · Python" },
  { id: "spark-taxi-fare", code: "Зачёт на Искре", kind: "задание · PySpark" },
] as const;

const ABOUT =
  "Условие, редактор, проверка решения и вердикт. Единственная форма с проверкой: закрепить урок, когда читатель пишет решение сам.";

type ShowcaseExercisesProps = {
  locale: Locale;
  catalogue: ReadonlyMap<string, ExerciseDefinition>;
};

export function ShowcaseExercises({ locale, catalogue }: ShowcaseExercisesProps) {
  return ZACHET.map(({ id, code, kind }) => {
    const exercise = catalogue.get(id);
    return (
      <ToolSection key={id} id={`zachet-${id}`} code={code} kind={kind} about={ABOUT}>
        {exercise ? (
          <Exercise exercise={exercise} locale={locale} />
        ) : (
          <p className="opacity-60">
            Задания <code>{id}</code> нет в базе — блок не нарисован.
          </p>
        )}
      </ToolSection>
    );
  });
}
