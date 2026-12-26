"use client";

import { useState } from "react";

import type { Locale } from "@/shared/api/types";

import type { ExerciseDefinition } from "../types";

import { ExerciseEditor, ExerciseResult, ExerciseStatement, ExerciseToolbar } from "./ExerciseParts";
import { ExerciseHints, ExerciseVerdict } from "./ExerciseFeedback";
import { ExerciseProvider, useExercise } from "./ExerciseProvider";
import { SchemaExplorer } from "./SchemaExplorer";

/**
 * Учебное задание целиком: условие, редактор, запуск, результат, проверка и
 * подсказки.
 *
 * Блок собран так, чтобы стоять прямо в теле статьи и не выглядеть вставленным
 * снаружи: тот же фон, те же рамки и та же подсветка кода, что у остального
 * материала. Читатель не переходит в другой инструмент — он продолжает читать,
 * только теперь ещё и пишет код.
 *
 * Leo здесь нет и не должно быть: он один на весь сайт и живёт в чате, а этим
 * блоком управляет через реестр — попросить «реши задание» можно, не открывая
 * ничего рядом с редактором.
 *
 * На узком экране разделы разложены по вкладкам, а не сжаты в одну колонку:
 * условие, код и результат по очереди занимают весь экран, потому что читать
 * условие и писать код одновременно на телефоне всё равно нельзя.
 */

type Pane = "task" | "editor" | "result" | "data";

const PANES: Pane[] = ["task", "editor", "result", "data"];

/** Показывать раздел на узком экране или спрятать до его вкладки. */
function paneClass(pane: Pane, active: Pane): string {
  return pane === active ? "" : "max-md:hidden";
}

function ExerciseBody() {
  const { meta } = useExercise();
  const { labels, exercise } = meta;
  const [pane, setPane] = useState<Pane>("task");

  const paneLabel: Record<Pane, string> = {
    task: labels.tabTask,
    editor: labels.tabEditor,
    result: labels.tabResult,
    data: labels.tabData,
  };

  return (
    <section
      data-lab-block={meta.blockId}
      className="lab-block @container my-8 overflow-hidden rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-surface)]"
    >
      {/* Переключатель разделов только на узком экране: на широком они видны
          разом. Роли вкладок здесь намеренно нет — те же самые разделы на
          широком экране показаны все сразу и панелями вкладок не являются, а
          `role="tab"` без настоящих `tabpanel` обещает диктору связь, которой
          в разметке не будет. Кнопки с `aria-pressed` описывают то, что
          происходит на самом деле: включён один из четырёх видов. */}
      <div
        aria-label={exercise.title}
        className="flex gap-1 border-b border-[var(--color-divider)] px-2 py-1.5 md:hidden"
      >
        {PANES.map((item) => (
          <button
            key={item}
            type="button"
            aria-pressed={pane === item}
            onClick={() => setPane(item)}
            className={
              pane === item
                ? "rounded-full bg-[var(--color-text)] px-3 py-1.5 text-[12.5px] font-bold text-[var(--color-bg)]"
                : "rounded-full px-3 py-1.5 text-[12.5px] opacity-60"
            }
          >
            {paneLabel[item]}
          </button>
        ))}
      </div>

      <div className={`px-4 py-4 ${paneClass("task", pane)}`}>
        <ExerciseStatement />
      </div>

      <div className={`border-t border-[var(--color-divider)] ${paneClass("editor", pane)}`}>
        <ExerciseEditor />
        <ExerciseToolbar />
      </div>

      <div className={paneClass("result", pane)}>
        <div className="border-t border-[var(--color-divider)] bg-[var(--color-bg)]">
          <ExerciseResult />
        </div>
        <ExerciseVerdict />
        <ExerciseHints />
      </div>

      {/* Обзор данных на широком экране прячется в раскрывающийся блок:
          он нужен не всегда, а места занимает много. */}
      <details
        className={`border-t border-[var(--color-divider)] max-md:hidden ${
          exercise.dataset_id === undefined ? "hidden" : ""
        }`}
      >
        <summary className="cursor-pointer px-4 py-2.5 text-[11px] font-bold tracking-[0.08em] uppercase opacity-55">
          {labels.dataTitle}
        </summary>
        <SchemaExplorer datasetId={exercise.dataset_id} labels={labels} />
      </details>

      <div className={`border-t border-[var(--color-divider)] md:hidden ${paneClass("data", pane)}`}>
        <SchemaExplorer datasetId={exercise.dataset_id} labels={labels} />
      </div>
    </section>
  );
}

/**
 * Готовый блок задания.
 *
 * Раскладка по умолчанию — та, что стоит в статье. Если понадобится другая,
 * страница собирает её из частей вокруг `ExerciseProvider` сама.
 */
export function Exercise({ exercise, locale }: { exercise: ExerciseDefinition; locale: Locale }) {
  return (
    <ExerciseProvider exercise={exercise} locale={locale}>
      <ExerciseBody />
    </ExerciseProvider>
  );
}
