"use client";

import { useId, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { at, type Line } from "../../../lib/metrics-regression";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";
import { STUDENTS } from "./data";
import { TEXT } from "./descent-text";
import { MseHistoryChart } from "./MseHistoryChart";
import { BEST, BEST_MSE, RATE, gradient, mse } from "./descent-math";

/**
 * Градиентный спуск на той же задаче, что и вся статья.
 *
 * Закрытое решение у линейной регрессии есть, и доска существует не затем,
 * чтобы его заменить, а затем, чтобы показать: спуск приходит туда же.
 * Читатель ставит прямую руками — нарочно плохо, — а потом отдаёт шаги
 * алгоритму и смотрит, как ошибка падает по итерациям.
 *
 * Правая половина важнее левой. На ней сумма квадратов по шагам, и по ней
 * видно то, чего на облаке точек не разглядеть: первые шаги съедают почти всю
 * ошибку, дальше кривая выполаживается, и последние проценты стоят сотен
 * итераций. Подробный разбор самого спуска — в отдельной статье; здесь только
 * то, что относится к регрессии.
 */

const VIEW_W = 520;
const VIEW_H = 360;
const PAD = 48;

const X_MIN = 0;
const X_MAX = 12;
const Y_MIN = 40;
const Y_MAX = 115;

function sx(hours: number): number {
  return PAD + ((hours - X_MIN) / (X_MAX - X_MIN)) * (VIEW_W - PAD - 18);
}

function sy(score: number): number {
  return VIEW_H - PAD - ((score - Y_MIN) / (Y_MAX - Y_MIN)) * (VIEW_H - PAD - 18);
}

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
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - PAD + 18} textAnchor="middle">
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

export function DescentBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [b0, setB0] = useState(58);
  const [b1, setB1] = useState(1.5);
  const [history, setHistory] = useState<readonly number[]>([]);

  const line: Line = { intercept: b0, slope: b1 };
  const current = mse(line);
  const g = gradient(line);
  const gap = current - BEST_MSE;

  const walk = (steps: number) => {
    let at0 = b0;
    let at1 = b1;
    const track = [...history];
    if (track.length === 0) track.push(mse({ intercept: at0, slope: at1 }));
    for (let i = 0; i < steps; i += 1) {
      const step = gradient({ intercept: at0, slope: at1 });
      at0 -= RATE * step.b0;
      at1 -= RATE * step.b1;
      track.push(mse({ intercept: at0, slope: at1 }));
    }
    setB0(at0);
    setB1(at1);
    setHistory(track.slice(-400));
  };

  const reset = () => {
    setB0(58);
    setB1(1.5);
    setHistory([]);
  };

  const verdict =
    gap < 0.01
      ? t.settled
      : history.length === 0
        ? t.start
        : Math.abs(g.b0) > Math.abs(g.b1) * 0.5
          ? t.running
          : t.slow;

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
            <line
              className="lr-line"
              data-loss="absolute"
              x1={sx(X_MIN)}
              y1={sy(at(BEST, X_MIN))}
              x2={sx(X_MAX)}
              y2={sy(at(BEST, X_MAX))}
            />
            <line
              className="lr-line"
              x1={sx(X_MIN)}
              y1={sy(at(line, X_MIN))}
              x2={sx(X_MAX)}
              y2={sy(at(line, X_MAX))}
            />
            {STUDENTS.map((point, index) => (
              <circle key={`p${index}`} className="lr-point" cx={sx(point.x)} cy={sy(point.y)} r={5} />
            ))}
          </svg>
        </figure>

        <p className="mtb-caption">{t.chart}</p>
        <MseHistoryChart history={history} label={t.chart} />
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Slider
          id={`${ids}-b0`}
          label={t.b0}
          value={b0}
          display={b0.toFixed(2)}
          min={30}
          max={90}
          step={0.5}
          onChange={(value) => {
            setB0(value);
            setHistory([]);
          }}
        />
        <Slider
          id={`${ids}-b1`}
          label={t.b1}
          value={b1}
          display={b1.toFixed(2)}
          min={-2}
          max={10}
          step={0.1}
          onChange={(value) => {
            setB1(value);
            setHistory([]);
          }}
        />
        <div className="mtb-presets">
          <button type="button" onClick={() => walk(1)}>
            {t.one}
          </button>
          <button type="button" onClick={() => walk(10)}>
            {t.ten}
          </button>
          <button type="button" onClick={() => walk(100)}>
            {t.hundred}
          </button>
          <button type="button" onClick={reset}>
            {t.reset}
          </button>
        </div>
      </Controls>

      <Readout>
        <Cell label={t.iteration} value={String(Math.max(history.length - 1, 0))} />
        <Cell label={t.value} value={show(current, 3)} tone="lead" />
        <Cell label={t.gap} value={show(gap, 3)} tone={gap < 0.01 ? undefined : "warn"} />
        <Cell label={t.gradB0} value={show(g.b0, 3)} />
        <Cell label={t.gradB1} value={show(g.b1, 3)} />
      </Readout>

      <Verdict tone={gap < 0.01 ? "good" : undefined}>{verdict}</Verdict>
    </Board>
  );
}
