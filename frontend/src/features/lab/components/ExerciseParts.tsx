"use client";

import { RichText } from "@/features/leo/components/blocks/RichText";

import { useCompletion } from "../hooks/useCompletion";
import type { RunStatus } from "../types";
import { CodeEditor } from "./editor/CodeEditor";
import { ExecutionStatus } from "./ExecutionStatus";
import { useExercise } from "./ExerciseProvider";
import { OutputPanel } from "./OutputPanel";

/**
 * Части задания.
 *
 * Каждая читает состояние из провайдера и ничего не принимает пропсами:
 * страница собирает из них ту раскладку, которая ей нужна, — в статье одну, в
 * мастерской другую, — не передавая через себя ни код, ни результат.
 */

// --- Условие -------------------------------------------------------------

export function ExerciseStatement() {
  const { meta } = useExercise();
  const { exercise, labels } = meta;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-full bg-[var(--color-accent-200)] px-2.5 py-1 text-[11px] font-bold tracking-[0.08em] text-[var(--color-accent-900)] uppercase">
          {labels.task}
        </span>
        <span className="rounded-full border border-[var(--color-divider)] px-2.5 py-1 text-[11px] font-bold tracking-[0.06em] uppercase opacity-70">
          {labels.language[exercise.language]}
        </span>
      </div>

      <h3 className="font-heading text-[19px] leading-[1.25]">{exercise.title}</h3>

      <div className="flex flex-col gap-2 text-[15px] leading-[1.6]">
        <RichText text={exercise.statement} />
      </div>

      {exercise.requirements.length === 0 ? null : (
        <div className="rounded-[12px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-3">
          <p className="mb-1.5 text-[11px] font-bold tracking-[0.08em] uppercase opacity-55">
            {labels.requirements}
          </p>
          <ul className="flex list-disc flex-col gap-1 pl-4 text-[14px] leading-[1.55]">
            {exercise.requirements.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

// --- Редактор ------------------------------------------------------------

export function ExerciseEditor() {
  const { state, actions, meta } = useExercise();
  const complete = useCompletion(meta.exercise.language, meta.exercise.dataset_id);

  return (
    <CodeEditor
      value={state.code}
      language={meta.exercise.language}
      onChange={actions.setCode}
      onRun={actions.run}
      complete={complete}
      label={`${meta.labels.language[meta.exercise.language]} — ${meta.exercise.title}`}
    />
  );
}

// --- Панель запуска ------------------------------------------------------

/** Состояние строки запуска выводится из фазы, а не хранится отдельно. */
function statusOf(state: ReturnType<typeof useExercise>["state"]): RunStatus {
  if (state.isRunning || state.isChecking) return "running";
  if (!state.result) return "idle";
  return state.result.status;
}

export function ExerciseToolbar() {
  const { state, actions, meta } = useExercise();
  const { labels } = meta;
  const busy = state.isRunning || state.isChecking;

  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-[var(--color-divider)] px-3 py-2.5">
      <ExecutionStatus
        status={statusOf(state)}
        labels={labels}
        elapsedMs={state.result?.elapsed_ms ?? null}
        executionCount={state.result?.execution_count ?? null}
      />

      {/* На узком экране «Запустить» уходит влево: справа внизу висит
          плавающая кнопка Leo, и главное действие задания оказывалось под
          ней. Порядок в разметке при этом не меняется — читающий с клавиатуры
          и экранный диктор идут от вспомогательных действий к главному. */}
      <div className="ml-auto flex flex-wrap items-center gap-2 max-md:w-full max-md:justify-start">
        <button
          type="button"
          onClick={actions.reset}
          disabled={busy}
          className="rounded-full px-3 py-1.5 text-[13px] opacity-65 transition-opacity hover:opacity-100 disabled:opacity-30"
        >
          {labels.reset}
        </button>

        <button
          type="button"
          onClick={actions.check}
          disabled={!state.canCheck}
          className="rounded-full border border-[var(--color-divider)] px-3.5 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)] disabled:opacity-35"
        >
          {state.isChecking ? labels.checking : labels.check}
        </button>

        {state.isRunning ? (
          <button
            type="button"
            onClick={actions.stop}
            className="rounded-full bg-[var(--color-surface)] px-4 py-1.5 text-[13px] font-bold max-md:order-first"
          >
            {labels.stop}
          </button>
        ) : (
          <button
            type="button"
            onClick={actions.run}
            title={labels.runHint}
            className="rounded-full bg-[var(--color-accent)] px-4 py-1.5 text-[13px] font-bold text-[var(--color-on-accent)] transition-opacity hover:opacity-90 max-md:order-first"
          >
            {labels.run}
          </button>
        )}
      </div>
    </div>
  );
}

// --- Результат -----------------------------------------------------------

export function ExerciseResult() {
  const { state, meta } = useExercise();

  return (
    <OutputPanel
      result={state.result}
      isRunning={state.isRunning}
      live={state.live}
      labels={meta.labels}
      locale={meta.locale}
      session={{ id: `exercise-${meta.exercise.id}`, language: meta.exercise.language }}
    />
  );
}
