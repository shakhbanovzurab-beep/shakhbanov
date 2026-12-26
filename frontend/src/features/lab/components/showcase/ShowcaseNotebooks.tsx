import type { Locale } from "@/shared/api/types";

import { JupyterWorkspace } from "../notebook/JupyterWorkspace";
import { PySparkNotebook } from "../workspaces";

import { ToolSection } from "./ToolSection";

/**
 * Тетради и Мост.
 *
 * Мост показан Тетрадью, потому что другого лица у него нет: ячейка
 * `%%sql` бывает только в блокноте на Python, и увидеть канал можно лишь
 * так — запрос в одной ячейке, датафрейм в следующей.
 */

const UDAV_CELLS = [
  { kind: "text", source: "Сначала соберём данные, потом посчитаем по ним статистику." },
  { kind: "code", source: 'orders = [1290, 450, 780, 2340, 990, 310, 1875, 640]\nprint(len(orders), "заказов")' },
  {
    kind: "code",
    source: 'average = round(sum(orders) / len(orders), 2)\nprint("средний чек:", average)',
  },
] as const;

const MOST_CELLS = [
  {
    kind: "text",
    source:
      "Ячейка `%%sql` уходит в Архив, а в сессию Удава приезжает готовый датафрейм под именем из `--into`.",
  },
  {
    kind: "code",
    source:
      "%%sql --dataset dvdrental --into films\nSELECT title, rating, length FROM film",
  },
  { kind: "code", source: 'films.groupby("rating")["length"].mean().round(1)' },
] as const;

export function ShowcaseNotebooks({ locale }: { locale: Locale }) {
  return (
    <>
      <ToolSection
        id="tetrad-udav"
        code="Тетрадь на Удаве"
        kind="блокнот Jupyter · Python"
        about="Ячейки кода и текста с общей сессией: следующий шаг видит переменные предыдущего. Для пошагового разбора. Текстовая ячейка правится двойным щелчком."
      >
        <JupyterWorkspace
          language="python"
          locale={locale}
          title="Тетрадь на Удаве"
          course="python-basics"
          initialCells={[...UDAV_CELLS]}
        />
      </ToolSection>

      <ToolSection
        id="tetrad-iskra"
        code="Тетрадь на Искре"
        kind="блокнот Jupyter · PySpark"
        about="Тот же блокнот на PySpark: чтение озера, схема, агрегация — по ячейке на шаг."
      >
        <PySparkNotebook locale={locale} title="Тетрадь на Искре" />
      </ToolSection>

      <ToolSection
        id="most"
        code="Мост"
        kind="канал данных · SQL → Python"
        about="Удав и Искра данных не видят — их привозит Мост. Ходит в одну сторону: из SQL в Python. Результат между языками переносится через lab.put и lab.get."
      >
        <JupyterWorkspace
          language="python"
          locale={locale}
          title="Мост в Тетради на Удаве"
          datasetId="dvdrental"
          course="python-basics"
          initialCells={[...MOST_CELLS]}
        />
      </ToolSection>
    </>
  );
}
