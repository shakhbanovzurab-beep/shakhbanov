"use client";

/** Обратная связь по заданию: вердикт проверки и подсказки. Как и остальные части, читает состояние из провайдера. */

import { fill } from "../lib/labels";
import { useExercise } from "./ExerciseProvider";

// --- Вердикт проверки ----------------------------------------------------

/** Заголовок и тон вердикта: три исхода, у каждого свои слова. */
const VERDICT_TONE = {
  correct: "var(--color-accent-2)",
  partial: "var(--color-accent)",
  incorrect: "var(--color-divider)",
} as const;

export function ExerciseVerdict() {
  const { state, actions, meta } = useExercise();
  const { labels } = meta;
  const { verdict } = state;

  if (!verdict) return null;

  const title =
    verdict.verdict === "correct"
      ? labels.verdictCorrect
      : verdict.verdict === "partial"
        ? labels.verdictPartial
        : labels.verdictIncorrect;
  const passed = verdict.checks.filter((check) => check.passed).length;

  return (
    <section
      aria-live="polite"
      className="border-t border-[var(--color-divider)] px-4 py-3.5"
      style={{ background: "color-mix(in srgb, var(--color-surface) 55%, transparent)" }}
    >
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="text-[15px] font-bold">{title}</p>
        <p className="text-[13px] opacity-70">{verdict.message}</p>
        {verdict.checks.length === 0 ? null : (
          <p className="ml-auto text-[12px] opacity-55 tabular-nums">
            {fill(labels.scoreLabel, { done: passed, total: verdict.checks.length })}
          </p>
        )}
      </div>

      <div className="mt-2.5 h-1 overflow-hidden rounded-full bg-[var(--color-divider)]">
        <div
          className="lab-score h-full rounded-full"
          style={{
            width: `${Math.round(verdict.score * 100)}%`,
            background: VERDICT_TONE[verdict.verdict],
          }}
        />
      </div>

      {verdict.checks.length === 0 ? null : (
        <ul className="mt-3 flex flex-col gap-1.5 text-[13px]">
          {verdict.checks.map((check) => (
            <li key={check.id} className="flex items-start gap-2">
              <span
                aria-hidden
                className="mt-[7px] size-1.5 flex-none rounded-full"
                style={{
                  background: check.passed ? "var(--color-accent-2)" : "var(--color-accent)",
                }}
              />
              <span>
                <span className={check.passed ? "" : "font-bold"}>{check.label}</span>
                {check.detail === null ? null : (
                  <span className="opacity-65"> — {check.detail}</span>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}

      {verdict.verdict === "correct" && state.phase !== "completed" ? (
        <button
          type="button"
          onClick={actions.complete}
          className="mt-3 rounded-full bg-[var(--color-accent-2)] px-4 py-1.5 text-[13px] font-bold text-[var(--color-text)]"
        >
          {labels.finish}
        </button>
      ) : null}

      {state.phase === "completed" ? (
        <p className="mt-3 text-[13px] font-bold opacity-70">{labels.finished}</p>
      ) : null}
    </section>
  );
}

// --- Подсказки -----------------------------------------------------------

export function ExerciseHints() {
  const { state, actions, meta } = useExercise();
  const { exercise, labels } = meta;

  if (exercise.hints.length === 0) return null;
  const opened = exercise.hints.slice(0, state.revealedHints);
  const left = exercise.hints.length - opened.length;

  return (
    <section className="border-t border-[var(--color-divider)] px-4 py-3">
      <div className="flex items-center gap-3">
        <p className="text-[11px] font-bold tracking-[0.08em] uppercase opacity-55">
          {labels.hints}
        </p>
        {left > 0 ? (
          <button
            type="button"
            onClick={actions.revealHint}
            className="ml-auto rounded-full border border-[var(--color-divider)] px-3 py-1 text-[12.5px] transition-colors hover:bg-[var(--color-surface)]"
          >
            {labels.hintOpen}
            <span className="ml-1.5 opacity-55">{fill(labels.hintsLeft, { n: left })}</span>
          </button>
        ) : (
          <p className="ml-auto text-[12.5px] opacity-45">{labels.hintsAllOpen}</p>
        )}
      </div>

      {opened.length === 0 ? null : (
        <ol className="mt-2.5 flex list-decimal flex-col gap-1.5 pl-4 text-[14px] leading-[1.55]">
          {opened.map((hint) => (
            <li key={hint}>{hint}</li>
          ))}
        </ol>
      )}
    </section>
  );
}
