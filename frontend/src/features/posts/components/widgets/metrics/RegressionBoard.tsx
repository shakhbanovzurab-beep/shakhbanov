"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { at, fitLeastAbsolute, fitLeastSquares, type Line, type Pair, type Point, regress } from "../../../lib/metrics-regression";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { TEXT } from "./regression-text";

/**
 * Ошибки регрессии и то, как на них действует один-единственный выброс.
 *
 * Что здесь понятно через взаимодействие: MAE, RMSE и MedAE — не три способа
 * сказать одно и то же. Читатель тянет ползунок выброса и видит, что MedAE не
 * шевелится, MAE растёт линейно, а RMSE — быстрее всех. И второе, менее
 * очевидное: переключатель функции потерь показывает, что выбор метрики — это
 * не отчётность, а решение о том, какую статистику предсказывает модель.
 * Прямая под квадратом тянется к выбросу, прямая под модулем его не замечает.
 */

// Двенадцать наблюдений вокруг прямой y = 3x + 8. Числа выписаны, а не
// сгенерированы: читатель должен иметь возможность повторить расчёт.
const BASE: readonly Point[] = [
  { x: 1, y: 11 },
  { x: 2, y: 13 },
  { x: 3, y: 18 },
  { x: 4, y: 20 },
  { x: 5, y: 24 },
  { x: 6, y: 25 },
  { x: 7, y: 30 },
  { x: 8, y: 32 },
  { x: 9, y: 34 },
  { x: 10, y: 39 },
  { x: 11, y: 41 },
  { x: 12, y: 45 },
];

/** Наблюдение, которому достаётся выброс: середина облака, чтобы рычаг был виден. */
const SPOILED = 6;

const VIEW_W = 520;
const VIEW_H = 300;
const PAD_L = 42;
const PAD_B = 28;
const X_MAX = 13;
const Y_MAX = 170;

function sx(x: number): number {
  return PAD_L + (x / X_MAX) * (VIEW_W - PAD_L - 14);
}

function sy(y: number): number {
  return VIEW_H - PAD_B - (y / Y_MAX) * (VIEW_H - PAD_B - 14);
}

type Loss = "squares" | "absolute";

const GRID = (
  <g className="mtb-grid">
    {[0, 40, 80, 120, 160].map((tick) => (
      <line key={tick} x1={sx(0)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[0, 40, 80, 120, 160].map((tick) => (
      <text key={tick} x={PAD_L - 8} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
  </g>
);

export function RegressionBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [outlier, setOutlier] = useState(0);
  const [loss, setLoss] = useState<Loss>("squares");

  const points = useMemo(
    () => BASE.map((point, index) => (index === SPOILED ? { ...point, y: point.y + outlier } : point)),
    [outlier],
  );

  const line: Line = useMemo(() => {
    const fitted = loss === "squares" ? fitLeastSquares(points) : fitLeastAbsolute(points);
    return fitted ?? { slope: 0, intercept: 0 };
  }, [points, loss]);

  const pairs: Pair[] = points.map((point) => ({ y: point.y, hat: at(line, point.x) }));
  const scores = regress(pairs);

  const note = outlier < 10 ? "verdictClean" : loss === "squares" ? "verdictSquares" : "verdictAbsolute";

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
            <line className="mtb-axis" x1={sx(0)} x2={sx(X_MAX)} y1={sy(0)} y2={sy(0)} />

            <line
              className="mtb-fit"
              x1={sx(0)}
              y1={sy(Math.max(0, Math.min(Y_MAX, at(line, 0))))}
              x2={sx(X_MAX)}
              y2={sy(Math.max(0, Math.min(Y_MAX, at(line, X_MAX))))}
            />

            {points.map((point, index) => (
              <line
                key={`e${point.x}`}
                className="mtb-residual"
                x1={sx(point.x)}
                x2={sx(point.x)}
                y1={sy(Math.min(Y_MAX, point.y))}
                y2={sy(Math.max(0, Math.min(Y_MAX, pairs[index].hat)))}
              />
            ))}

            {points.map((point, index) => (
              <circle
                key={`p${point.x}`}
                className="mtb-point"
                data-spoiled={index === SPOILED && outlier > 0 ? "" : undefined}
                cx={sx(point.x)}
                cy={sy(Math.min(Y_MAX, point.y))}
                r={index === SPOILED ? 6 : 4.5}
              />
            ))}
          </svg>
        </figure>
      </Stage>

      <Controls>
        <Slider
          id={`${ids}-outlier`}
          label={t.outlier}
          value={outlier}
          display={outlier === 0 ? "—" : `+${outlier}`}
          min={0}
          max={120}
          step={1}
          onChange={setOutlier}
        />
        <Presets
          label={t.fit}
          active={loss}
          options={[
            { id: "squares" as Loss, title: t.squares },
            { id: "absolute" as Loss, title: t.absolute },
          ]}
          onPick={setLoss}
        />
      </Controls>

      <Readout>
        <Cell label={t.mae} value={show(scores.mae, 2)} hint={t.maeHint} tone="lead" />
        <Cell label={t.rmse} value={show(scores.rmse, 2)} hint={t.rmseHint} tone="lead" />
        <Cell label={t.mse} value={show(scores.mse, 1)} hint={t.mseHint} />
        <Cell label={t.medae} value={show(scores.medae, 2)} hint={t.medaeHint} />
        <Cell label={t.bias} value={show(scores.bias, 2)} hint={t.biasHint} />
        <Cell label={t.r2} value={show(scores.r2)} hint={t.r2Hint} />
        <Cell label={t.mape} value={`${show(scores.mape, 1)} %`} hint={t.mapeHint} />
        <Cell label={t.smape} value={`${show(scores.smape, 1)} %`} hint={t.smapeHint} />
        <Cell label={t.wape} value={`${show(scores.wape, 1)} %`} hint={t.wapeHint} />
        <Cell label={t.rmsle} value={show(scores.rmsle)} hint={t.rmsleHint} />
      </Readout>

      <Verdict tone={note === "verdictClean" ? "good" : "warn"}>{t[note]}</Verdict>
    </Board>
  );
}
