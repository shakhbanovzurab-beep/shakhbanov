"use client";

import type { ReactNode } from "react";

import { keyed } from "@/features/leo/lib/keyed";
import type { Block, RunResult } from "@/features/leo/types";

import type { CodeLabels } from "./code-labels";

/**
 * Ход запуска и его вывод.
 *
 * Отдельным компонентом, потому что к самому коду отношения не имеет: там
 * подсветка и номера строк, здесь — спиннер, поток вывода и артефакты.
 */
export function RunOutput({
  result,
  isRunning,
  labels,
  renderArtifact,
}: {
  result: RunResult | null;
  isRunning: boolean;
  labels: CodeLabels;
  renderArtifact: (block: Block, key: string) => ReactNode;
}) {
  // `div`, а не `p`: в статье абзац получает отступ под собой, и под строкой
  // хода внутри рамки блока оставалась пустая полоса.
  if (isRunning) {
    return (
      <div
        role="status"
        className="flex items-center gap-2 border-t border-[var(--color-divider)] bg-[var(--color-bg)] px-3.5 py-3 text-[12.5px] opacity-74"
      >
        <span
          aria-hidden
          className="size-3.5 animate-[spin_0.8s_linear_infinite] rounded-full border-2 border-[var(--color-divider)] border-t-[var(--color-accent)]"
        />
        {labels.running}…
      </div>
    );
  }

  if (result === null) return null;

  const ok = result.status === "ok";

  return (
    <>
      <pre
        className="m-0 overflow-auto border-t border-[var(--color-divider)] bg-[var(--color-bg)] px-3.5 py-3 font-mono text-[13px] leading-[1.6]"
        style={{ color: ok ? undefined : "var(--color-accent-700)" }}
      >
        {result.stdout}
        {ok && labels.elapsed
          ? `\n${labels.elapsed((result.elapsed_ms / 1000).toFixed(2))}`
          : null}
      </pre>

      {/* Артефакты запуска: датафрейм приходит тем же блоком, что и в
          обычном ответе, и рисуется так же; график из matplotlib — картинкой. */}
      {result.artifacts.length > 0 ? (
        <div className="flex flex-col gap-2.5 border-t border-[var(--color-divider)] bg-[var(--color-bg)] p-3.5">
          {keyed(result.artifacts, (artifact) => artifact.type).map(({ key, item }) =>
            item.type === "image" ? (
              // Картинка приходит из песочницы как base64 — это не файл
              // проекта, и оптимизировать её next/image нечем.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                key={key}
                src={`data:${item.mime};base64,${item.data}`}
                alt={labels.plot}
                className="mx-auto block h-auto max-w-full rounded-[10px] bg-white"
              />
            ) : (
              renderArtifact(item, key)
            ),
          )}
        </div>
      ) : null}
    </>
  );
}
