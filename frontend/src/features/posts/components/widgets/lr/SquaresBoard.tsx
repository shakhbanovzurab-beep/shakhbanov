"use client";

import { useId, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { at, fitLeastSquares, type Line } from "../../../lib/metrics-regression";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { TEXT } from "./squares-text";
import { shuffled, sumOfAbsolute, sumOfSquares } from "./squares-sample";

/**
 * Метод наименьших квадратов буквально: квадраты остатков на графике.
 *
 * Название метода сообщает, что именно он минимизирует, но почти нигде это не
 * показано как есть: квадрат остатка — это настоящий квадрат со стороной в
 * длину промаха, и сумма их площадей и есть та величина, которую мы уменьшаем.
 * Поставив прямую руками, читатель видит, как площадь растёт и убывает, и
 * почему одна далёкая точка весит столько же, сколько десяток близких: её
 * квадрат больше не вдвое, а вчетверо.
 *
 * Кнопка «лучшая прямая» ставит закрытое решение. Существенно, что её нельзя
 * победить ползунками: любая попытка даёт сумму больше, и это проверяемое
 * утверждение, а не обещание.
 */

const VIEW_W = 560;
const VIEW_H = 400;
const PAD = 48;

const X_MIN = 0;
const X_MAX = 12;
const Y_MIN = 40;
const Y_MAX = 115;

function sx(hours: number): number {
  return PAD + ((hours - X_MIN) / (X_MAX - X_MIN)) * (VIEW_W - PAD - 20);
}

function sy(score: number): number {
  return VIEW_H - PAD - ((score - Y_MIN) / (Y_MAX - Y_MIN)) * (VIEW_H - PAD - 20);
}

/**
 * Во сколько раз шире квадрат в единицах часов, чем высок в единицах баллов.
 *
 * Без этого множителя «квадрат» на экране был бы прямоугольником: у осей
 * разные единицы и разный масштаб, и сторона в десять баллов занимает совсем
 * не столько же пикселей, сколько сторона в десять часов.
 */
const ASPECT =
  ((X_MAX - X_MIN) / (Y_MAX - Y_MIN)) * ((VIEW_H - PAD - 20) / (VIEW_W - PAD - 20));

type Mode = "squares" | "lines";

const GRID = (
  <g className="mtb-grid">
    {[0, 3, 6, 9, 12].map((tick) => (
      <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
    ))}
    {[40, 60, 80, 100].map((tick) => (
      <line key={`h${tick}`} x1={sx(X_MIN)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[0, 3, 6, 9, 12].map((tick) => (
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - PAD + 20} textAnchor="middle">
        {tick}
      </text>
    ))}
    {[40, 60, 80, 100].map((tick) => (
      <text key={`y${tick}`} x={PAD - 10} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
  </g>
);

export function SquaresBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [slope, setSlope] = useState(3);
  const [intercept, setIntercept] = useState(58);
  const [mode, setMode] = useState<Mode>("squares");
  const [seed, setSeed] = useState(0);
  const clip = `lr-clip-${ids.replace(/[^a-zA-Z0-9]/g, "")}`;

  const points = shuffled(seed);
  const best = fitLeastSquares(points) as Line;
  const mean = points.reduce((total, point) => total + point.y, 0) / points.length;
  const spread = points.reduce((total, point) => total + (point.y - mean) ** 2, 0);

  const line: Line = { slope, intercept };
  const sse = sumOfSquares(points, line);
  const gap = sse - sumOfSquares(points, best);

  const verdict = gap < 0.5 ? t.exact : gap < 60 ? t.close : t.far;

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
            {/* Квадрат остатка у дальнего наблюдения шире, чем поле: сторона
                у него в длину промаха, а промах там самый крупный. Без
                обрезки он выезжает за оси и перечёркивает подписи. */}
            <defs>
              <clipPath id={clip}>
                <rect
                  x={sx(X_MIN)}
                  y={sy(Y_MAX)}
                  width={sx(X_MAX) - sx(X_MIN)}
                  height={sy(Y_MIN) - sy(Y_MAX)}
                />
              </clipPath>
            </defs>
            {GRID}
            {TICKS}

            <g clipPath={`url(#${clip})`}>
            {mode === "squares"
              ? points.map((point, index) => {
                  const hat = at(line, point.x);
                  const side = Math.abs(point.y - hat);
                  const top = Math.max(point.y, hat);
                  return (
                    <rect
                      key={`s${index}`}
                      className="lr-square"
                      x={sx(point.x)}
                      y={sy(top)}
                      width={Math.abs(sx(point.x + side * ASPECT) - sx(point.x))}
                      height={Math.abs(sy(top - side) - sy(top))}
                    />
                  );
                })
              : points.map((point, index) => (
                  <line
                    key={`r${index}`}
                    className="lr-residual"
                    x1={sx(point.x)}
                    y1={sy(point.y)}
                    x2={sx(point.x)}
                    y2={sy(at(line, point.x))}
                  />
                ))}
            </g>

            <line
              className="lr-line"
              x1={sx(X_MIN)}
              y1={sy(at(line, X_MIN))}
              x2={sx(X_MAX)}
              y2={sy(at(line, X_MAX))}
            />

            {points.map((point, index) => (
              <circle key={`p${index}`} className="lr-point" cx={sx(point.x)} cy={sy(point.y)} r={5} />
            ))}
          </svg>
        </figure>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Slider
          id={`${ids}-slope`}
          label={t.slope}
          value={slope}
          display={slope.toFixed(2)}
          min={0}
          max={9}
          step={0.05}
          onChange={setSlope}
        />
        <Slider
          id={`${ids}-intercept`}
          label={t.intercept}
          value={intercept}
          display={intercept.toFixed(1)}
          min={35}
          max={85}
          step={0.5}
          onChange={setIntercept}
        />
        <Presets
          label={t.look}
          active={mode}
          options={[
            { id: "squares" as Mode, title: t.squares },
            { id: "lines" as Mode, title: t.lines },
          ]}
          onPick={setMode}
        />
        <div className="mtb-presets">
          <button
            type="button"
            onClick={() => {
              setSlope(Math.round(best.slope * 20) / 20);
              setIntercept(Math.round(best.intercept * 2) / 2);
            }}
          >
            {t.best}
          </button>
          <button type="button" onClick={() => setSeed(seed + 1)}>
            {t.shuffle}
          </button>
        </div>
      </Controls>

      <Readout>
        <Cell label={t.sse} value={show(sse, 1)} tone="lead" />
        <Cell label={t.mse} value={show(sse / points.length, 2)} />
        <Cell label={t.mae} value={show(sumOfAbsolute(points, line) / points.length, 2)} />
        <Cell label={t.r2} value={show(1 - sse / spread, 3)} />
        <Cell label={t.slopeBest} value={show(best.slope, 3)} />
        <Cell label={t.gap} value={show(gap, 1)} tone={gap < 0.5 ? undefined : "warn"} />
      </Readout>

      <Verdict tone={gap < 0.5 ? "good" : undefined}>{verdict}</Verdict>
    </Board>
  );
}
