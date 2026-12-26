"use client";

import type { Locale } from "@/shared/api/types";

import { useEffect, useState } from "react";

import { LabApiProvider, useLabApi } from "../../api/LabApiProvider";
import type { ExerciseDefinition, LabLanguage } from "../../types";
import { Exercise } from "../Exercise";
import { JupyterWorkspace } from "../notebook/JupyterWorkspace";
import { LabConsole } from "../workspaces/LabConsole";

/**
 * Обёртки для директив в теле статьи.
 *
 * Автор пишет `::: widget exercise {...}` — и разбирать этот JSON приходится
 * здесь: параметры приходят из текста материала, а не из типизированного
 * кода, и любое поле может отсутствовать или оказаться не того типа. Уронить
 * из-за этого страницу нельзя, поэтому всё читается защитно, а на непонятном
 * блоке виджет просто ничего не рисует.
 *
 * Задание можно задать двумя способами: сослаться на готовое по `id` или
 * описать целиком прямо в статье. Второй путь понадобится, когда задания
 * начнёт отдавать бэкенд вместе с телом материала.
 */

type WidgetProps = { locale: Locale; options: Record<string, unknown> };

function text(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function list(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function optional(value: unknown): string | undefined {
  return typeof value === "string" && value !== "" ? value : undefined;
}

const LANGUAGES: LabLanguage[] = ["python", "sql", "pyspark"];

function language(
  value: unknown,
  fallback: LabLanguage = "python",
): LabLanguage {
  return LANGUAGES.find((item) => item === value) ?? fallback;
}

/**
 * Задание, описанное прямо в директиве.
 *
 * Второй способ — сослаться на готовое по `id`; тогда условие приезжает из
 * базы, а не из копии на клиенте. Копия разошлась бы с базой, и агент указывал
 * бы читателю на задание, которого тот не видит.
 */
function inlineExercise(
  options: Record<string, unknown>,
): ExerciseDefinition | null {
  const id = optional(options.id);
  if (id === undefined || options.statement === undefined) return null;

  return {
    id,
    language: language(options.language, "sql"),
    title: text(options.title, id),
    statement: text(options.statement),
    requirements: list(options.requirements),
    starter_code: text(options.starterCode),
    dataset_id: optional(options.dataset),
    hints: list(options.hints),
    timeout_ms:
      typeof options.timeoutMs === "number" ? options.timeoutMs : undefined,
    course: optional(options.course),
    article_slug: optional(options.article),
  };
}

/**
 * Задание, которое приезжает из базы по идентификатору.
 *
 * До ответа не рисуется ничего: скелет задания на пол-экрана дёргал бы вёрстку
 * статьи сильнее, чем его короткое отсутствие.
 */
function RemoteExercise({ id, locale }: { id: string; locale: Locale }) {
  const api = useLabApi();
  const [exercise, setExercise] = useState<ExerciseDefinition | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api
      .getExercise(id, controller.signal)
      .then(setExercise)
      // Задания может не быть — статью из-за этого ронять нельзя.
      .catch(() => setExercise(null));
    return () => controller.abort();
  }, [api, id]);

  return exercise ? <Exercise exercise={exercise} locale={locale} /> : null;
}

export function LabExerciseWidget({ locale, options }: WidgetProps) {
  const inline = inlineExercise(options);
  const id = optional(options.id);

  if (!inline && id === undefined) return null;

  return (
    <LabApiProvider>
      {inline ? (
        <Exercise exercise={inline} locale={locale} />
      ) : (
        <RemoteExercise id={id as string} locale={locale} />
      )}
    </LabApiProvider>
  );
}

export function LabNotebookWidget({ locale, options }: WidgetProps) {
  const raw = Array.isArray(options.cells) ? options.cells : [];
  const cells = raw.flatMap((item) => {
    if (typeof item !== "object" || item === null) return [];
    const cell = item as Record<string, unknown>;
    const kind = cell.kind === "text" ? "text" : "code";
    return [{ kind, source: text(cell.source) } as const];
  });

  return (
    <LabApiProvider>
      <JupyterWorkspace
        language={language(options.language)}
        locale={locale}
        title={optional(options.title)}
        datasetId={optional(options.dataset)}
        course={optional(options.course)}
        initialCells={cells.length > 0 ? cells : undefined}
      />
    </LabApiProvider>
  );
}

export function LabConsoleWidget({ locale, options }: WidgetProps) {
  const lang = language(options.language, "sql");

  return (
    <LabApiProvider>
      <LabConsole
        language={lang}
        locale={locale}
        initialCode={text(options.code)}
        datasetId={optional(options.dataset)}
        title={text(options.title, lang.toUpperCase())}
        course={optional(options.course)}
      />
    </LabApiProvider>
  );
}
