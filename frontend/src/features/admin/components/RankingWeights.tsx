"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { RankingConfig } from "@/features/admin/api/queries";

/** Подписи весов — как в прототипе админки. */
const WEIGHTS = [
  { key: "content_similarity", label: "Похожесть по содержанию" },
  { key: "reading_history", label: "История чтения" },
  { key: "freshness", label: "Свежесть" },
  { key: "popularity", label: "Популярность" },
  { key: "diversity", label: "Разнообразие" },
] as const;

const COLD_START = [
  { key: "popular", label: "Популярное за месяц" },
  { key: "fresh", label: "Свежее" },
  { key: "picks", label: "Выбор автора" },
] as const;

type WeightKey = (typeof WEIGHTS)[number]["key"];

export function RankingWeights({ config }: { config: RankingConfig }) {
  const router = useRouter();
  const [draft, setDraft] = useState(config);
  const [isPending, startTransition] = useTransition();
  const [isSaved, setSaved] = useState(false);

  const total = WEIGHTS.reduce((sum, weight) => sum + draft[weight.key], 0);

  const save = (patch: Partial<RankingConfig>) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    setSaved(false);
    startTransition(async () => {
      const response = await fetch("/api/v1/admin/recsys/ranking", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      });
      if (response.ok) {
        setSaved(true);
        router.refresh();
      }
    });
  };

  return (
    <div className="rounded-2xl border border-[var(--color-divider)] p-6">
      <h2 className="mb-1 text-[16px] font-bold">Веса ранжирования</h2>
      <p className="mb-6 text-[14px] opacity-70">
        Сумма нормируется автоматически. Изменения применяются к следующей выдаче.
      </p>

      <div className="space-y-5">
        {WEIGHTS.map((weight) => {
          const value = draft[weight.key];
          // Показываем долю после нормировки — именно она влияет на выдачу.
          const share = total > 0 ? value / total : 0;
          return (
            <div key={weight.key}>
              <label
                htmlFor={`weight-${weight.key}`}
                className="mb-2 flex justify-between text-[14px]"
              >
                <span className="opacity-75">{weight.label}</span>
                <span className="font-mono font-bold">{share.toFixed(2)}</span>
              </label>
              <input
                id={`weight-${weight.key}`}
                type="range"
                min={0}
                max={100}
                value={Math.round(value * 100)}
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    [weight.key as WeightKey]: Number(event.target.value) / 100,
                  }))
                }
                onPointerUp={() => save({ [weight.key]: draft[weight.key] })}
                onKeyUp={() => save({ [weight.key]: draft[weight.key] })}
                className="w-full accent-[var(--color-accent)]"
              />
            </div>
          );
        })}
      </div>

      <div className="mt-8">
        <p className="mb-3 text-[16px] font-bold">Холодный старт</p>
        <div className="flex flex-wrap gap-2">
          {COLD_START.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => save({ cold_start_strategy: option.key })}
              aria-pressed={draft.cold_start_strategy === option.key}
              className={`rounded-full border px-4 py-2 text-[14px] font-bold transition-colors ${
                draft.cold_start_strategy === option.key
                  ? "border-transparent bg-[var(--color-text)] text-[var(--color-bg)]"
                  : "border-[var(--color-divider)] hover:bg-[var(--color-surface)]"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <p aria-live="polite" className="mt-4 h-4 text-[14px] opacity-70">
        {isPending ? "Сохраняю…" : isSaved ? "Сохранено" : ""}
      </p>
    </div>
  );
}
