"use client";

import { useId, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { at, fitLeastSquares, type Line } from "../../../lib/metrics-regression";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { FLATS } from "./flats";
import { TEXT } from "./story-text";

/**
 * Что делает линейная регрессия — за четыре шага.
 *
 * Доска повторяет ход рассуждения, с которого статья и начинается: сперва
 * самая глупая из осмысленных моделей — «у всех квартир средняя цена», потом
 * её промахи, потом прямая, которая эти промахи уменьшает, и наконец прогноз
 * для новой квартиры.
 *
 * Смысл именно в порядке. Прямая, показанная сразу, выглядит как нечто, что
 * просто провели через облако; прямая, показанная после горизонтали и её
 * остатков, выглядит как ответ на заданный вопрос. Числа под графиком меняются
 * вместе с шагом, и видно, что сумма квадратов падает с 858.8 до 59.7 —
 * это и есть то, что называют объяснённой долей разброса.
 */

const VIEW_W = 580;
const VIEW_H = 400;
const PAD = 58;

const X_MIN = 25;
const X_MAX = 150;
const Y_MIN = 0;
const Y_MAX = 32;

function sx(area: number): number {
  return PAD + ((area - X_MIN) / (X_MAX - X_MIN)) * (VIEW_W - PAD - 20);
}

function sy(price: number): number {
  return VIEW_H - PAD - ((price - Y_MIN) / (Y_MAX - Y_MIN)) * (VIEW_H - PAD - 20);
}

const BEST = fitLeastSquares(FLATS) as Line;
const MEAN = FLATS.reduce((total, flat) => total + flat.y, 0) / FLATS.length;
const FLAT_LINE: Line = { slope: 0, intercept: MEAN };

function sumOfSquares(line: Line): number {
  let total = 0;
  for (const flat of FLATS) total += (flat.y - at(line, flat.x)) ** 2;
  return total;
}

const SST = sumOfSquares(FLAT_LINE);

type Step = "mean" | "errors" | "best" | "predict";
const ORDER: readonly Step[] = ["mean", "errors", "best", "predict"];

const GRID = (
  <g className="mtb-grid">
    {[25, 50, 75, 100, 125, 150].map((tick) => (
      <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
    ))}
    {[0, 8, 16, 24, 32].map((tick) => (
      <line key={`h${tick}`} x1={sx(X_MIN)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[25, 50, 75, 100, 125, 150].map((tick) => (
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - PAD + 20} textAnchor="middle">
        {tick}
      </text>
    ))}
    {[0, 8, 16, 24, 32].map((tick) => (
      <text key={`y${tick}`} x={PAD - 10} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
  </g>
);

const EDGE = { min: Math.min(...FLATS.map((f) => f.x)), max: Math.max(...FLATS.map((f) => f.x)) };

export function StoryBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [step, setStep] = useState<Step>("mean");
  const [ask, setAsk] = useState(85);

  const line = step === "mean" || step === "errors" ? FLAT_LINE : BEST;
  const total = sumOfSquares(line);
  const inside = ask >= EDGE.min && ask <= EDGE.max;
  const answer = at(BEST, ask);

  const verdict = { mean: t.v1, errors: t.v2, best: t.v3, predict: t.v4 }[step];

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot">
          <svg
            viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label={t.figure}
          >
            {GRID}
            {TICKS}

            {step === "errors"
              ? FLATS.map((flat, index) => (
                  <line
                    key={`r${index}`}
                    className="lr-residual"
                    x1={sx(flat.x)}
                    y1={sy(flat.y)}
                    x2={sx(flat.x)}
                    y2={sy(at(line, flat.x))}
                  />
                ))
              : null}

            <line
              className="lr-line"
              x1={sx(X_MIN)}
              y1={sy(at(line, X_MIN))}
              x2={sx(X_MAX)}
              y2={sy(at(line, X_MAX))}
            />

            {FLATS.map((flat, index) => (
              <circle key={`p${index}`} className="lr-point" cx={sx(flat.x)} cy={sy(flat.y)} r={5} />
            ))}

            {step === "predict" ? (
              <g className="lr-ask" data-outside={inside ? undefined : ""}>
                <line x1={sx(ask)} y1={sy(Y_MIN)} x2={sx(ask)} y2={sy(answer)} />
                <line x1={sx(X_MIN)} y1={sy(answer)} x2={sx(ask)} y2={sy(answer)} />
                <circle cx={sx(ask)} cy={sy(answer)} r={7} />
              </g>
            ) : null}

            <g className="mtb-tick">
              <text x={sx((X_MIN + X_MAX) / 2)} y={VIEW_H - 12} textAnchor="middle">
                {t.area}
              </text>
            </g>
          </svg>
        </figure>
      </Stage>

      <Controls>
        <Presets
          label={t.step}
          active={step}
          options={ORDER.map((id, index) => ({
            id,
            title: [t.s1, t.s2, t.s3, t.s4][index],
          }))}
          onPick={setStep}
        />
        {step === "predict" ? (
          <Slider
            id={`${ids}-ask`}
            label={t.ask}
            value={ask}
            display={`${ask} ${t.sqm}`}
            min={X_MIN}
            max={X_MAX}
            step={1}
            onChange={setAsk}
          />
        ) : null}
      </Controls>

      <Readout>
        <Cell
          label={t.model}
          value={
            line.slope === 0
              ? `${show(line.intercept, 2)}`
              : `${show(line.intercept, 2)} + ${show(line.slope, 3)}·${t.byArea}`
          }
        />
        <Cell label={t.sse} value={show(total, 1)} tone="lead" />
        <Cell label={t.r2} value={show(1 - total / SST, 3)} />
        {step === "predict" ? (
          <Cell
            label={t.answer}
            value={`${show(answer, 2)} ${t.mln}`}
            hint={inside ? t.inside : t.outside}
            tone={inside ? undefined : "warn"}
          />
        ) : null}
      </Readout>

      <Verdict tone={step === "best" ? "good" : step === "predict" ? "warn" : undefined}>
        {verdict}
      </Verdict>
    </Board>
  );
}
