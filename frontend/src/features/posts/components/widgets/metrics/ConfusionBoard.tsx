"use client";

import { useId, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { type Counts, derive, fBeta, percent, show } from "../../../lib/metrics";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { TEXT } from "./confusion-text";

/**
 * Матрица ошибок, из которой читатель сам выводит все пороговые метрики.
 *
 * Что здесь понятно через взаимодействие и непонятно из текста: метрики не
 * независимы. Читатель двигает одно число — и видит, что тронулось сразу
 * шесть. Особенно наглядны заготовки: «модель-константа» даёт accuracy 99 %
 * при полном отсутствии пользы, а «скрининг» показывает, что точность
 * рушится от одной только редкости болезни, при неизменных чувствительности
 * и специфичности.
 */

type PresetId = "screening" | "constant" | "fraud" | "spam" | "toy";

const PRESETS: Record<PresetId, Counts> = {
  // Десять тысяч человек, болен один процент. Тест ловит 90 % больных и
  // ошибается на 10 % здоровых — по учебнику хороший тест.
  screening: { tp: 90, fn: 10, fp: 990, tn: 8910 },
  // Тот же поток, но модель говорит «здоров» всем.
  constant: { tp: 0, fn: 100, fp: 0, tn: 9900 },
  // Десять тысяч транзакций, сто мошеннических, помечено сто двадцать.
  fraud: { tp: 80, fn: 20, fp: 40, tn: 9860 },
  // Десять тысяч писем, тысяча спамных; шесть писем улетело в спам зря.
  spam: { tp: 920, fn: 80, fp: 6, tn: 8994 },
  // Восемь объектов: столько, чтобы всё пересчитывалось в уме.
  toy: { tp: 4, fn: 1, fp: 1, tn: 2 },
};

const PRESET_IDS: readonly PresetId[] = ["screening", "constant", "fraud", "spam", "toy"];

/** Какой вывод показать под табло. Вынесено из разметки: это правило, а не вёрстка. */
function verdict(counts: Counts): "verdictEmpty" | "verdictConstant" | "verdictBaseRate" | "verdictGap" | "verdictFine" {
  const s = derive(counts);
  if (s.total === 0) return "verdictEmpty";
  if (s.precision === null) return "verdictConstant";
  if (s.recall !== null && s.recall > 0.6 && s.precision < 0.35) return "verdictBaseRate";
  if (s.recall !== null && Math.abs(s.recall - s.precision) > 0.25) return "verdictGap";
  return "verdictFine";
}

/** Ограничение на ввод: клетка матрицы — неотрицательное целое. */
function readCount(raw: string): number {
  const value = Number.parseInt(raw, 10);
  return Number.isFinite(value) && value > 0 ? Math.min(value, 1_000_000) : 0;
}

export function ConfusionBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [preset, setPreset] = useState<PresetId | null>("screening");
  const [counts, setCounts] = useState<Counts>(PRESETS.screening);
  const [beta, setBeta] = useState(1);

  const scores = derive(counts);
  const fb = fBeta(scores.precision, scores.recall, beta);
  const note = verdict(counts);

  const edit = (key: keyof Counts) => (raw: string) => {
    setPreset(null);
    setCounts((current) => ({ ...current, [key]: readCount(raw) }));
  };

  const box = (key: keyof Counts, label: string) => (
    <td className="mtb-box" data-kind={key}>
      <label htmlFor={`${ids}-${key}`}>{label}</label>
      <input
        id={`${ids}-${key}`}
        type="number"
        min={0}
        step={1}
        inputMode="numeric"
        value={counts[key]}
        onChange={(event) => edit(key)(event.target.value)}
      />
    </td>
  );

  return (
    <Board>
      <Stage>
        <table className="mtb-matrix">
          <thead>
            <tr>
              <td />
              <th scope="col">{t.predictedPositive}</th>
              <th scope="col">{t.predictedNegative}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">{t.actualPositive}</th>
              {box("tp", t.tp)}
              {box("fn", t.fn)}
            </tr>
            <tr>
              <th scope="row">{t.actualNegative}</th>
              {box("fp", t.fp)}
              {box("tn", t.tn)}
            </tr>
          </tbody>
        </table>
      </Stage>

      <Controls>
        <Presets
          label={t.situation}
          active={preset}
          options={PRESET_IDS.map((id) => ({ id, title: t[id] }))}
          onPick={(id) => {
            setPreset(id);
            setCounts(PRESETS[id]);
          }}
        />
        <Slider
          id={`${ids}-beta`}
          label={t.beta}
          value={beta}
          display={beta.toFixed(1)}
          min={0.2}
          max={4}
          step={0.1}
          onChange={setBeta}
        />
        <p className="mtb-hint">{t.betaHint}</p>
      </Controls>

      <Readout>
        <Cell label={t.total} value={scores.total.toLocaleString(locale)} />
        <Cell label={t.prevalence} value={percent(scores.prevalence, 2)} />
        <Cell label={t.accuracy} value={percent(scores.accuracy)} hint={t.accuracyHint} tone="lead" />
        <Cell
          label={t.precision}
          value={percent(scores.precision)}
          hint={t.precisionHint}
          tone={scores.precision === null ? "warn" : undefined}
        />
        <Cell label={t.recall} value={percent(scores.recall)} hint={t.recallHint} />
        <Cell label={t.specificity} value={percent(scores.specificity)} hint={t.specificityHint} />
        <Cell label={t.npv} value={percent(scores.npv)} hint={t.npvHint} />
        <Cell label={t.f1} value={show(scores.f1)} hint="2PR / (P+R)" />
        <Cell label={`F${beta.toFixed(1)}`} value={show(fb)} hint={t.betaHint} />
        <Cell label={t.balanced} value={percent(scores.balanced)} hint={t.balancedHint} />
        <Cell
          label={t.mcc}
          value={show(scores.mcc)}
          hint={t.mccHint}
          tone={scores.mcc === null ? "warn" : undefined}
        />
        <Cell label={t.kappa} value={show(scores.kappa)} hint={t.kappaHint} />
      </Readout>

      <Verdict tone={note === "verdictFine" ? "good" : "warn"}>{t[note]}</Verdict>
    </Board>
  );
}
