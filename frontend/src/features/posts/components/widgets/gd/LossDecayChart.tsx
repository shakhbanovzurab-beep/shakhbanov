"use client";

import type { Method } from "../../../lib/gd-steps";
import { DEPTH, MIN_DECADES } from "./optimizer-race";

// Карта квадратная, а график падения потерь — широкий: по нему читают ход
// во времени, и сжимать его до квадрата рядом с картой значило бы сделать
// нечитаемыми оба. Поэтому они стоят друг под другом, а не бок о бок.
const CHART_W = 900;
const CHART_H = 260;
const CHART_PAD = 52;

type Decay = { readonly entry: { readonly id: Method }; readonly values: readonly number[] };

/** Падение потерь по итерациям для всех правил шага на одной логарифмической шкале. */
export function LossDecayChart({
  runs,
  steps,
  label,
}: {
  readonly runs: readonly Decay[];
  readonly steps: number;
  readonly label: string;
}) {
  // Общая шкала графика: у каждого правила свой хвост, но сравнивать их можно
  // только на одной высоте.
  //
  // Границы берутся из самих значений. С жёстким полом в 1e-14 нижние четыре
  // порядка шкалы пустовали всегда — за сто двадцать шагов туда не доходит
  // никто, — и все четыре кривые жались к верхней кромке, где их было не
  // различить.
  let top = DEPTH;
  let bottom = Number.POSITIVE_INFINITY;
  for (const item of runs) {
    for (const value of item.values) {
      if (value > top) top = value;
      if (value < bottom) bottom = value;
    }
  }
  const high = Math.log10(top);
  const low = Math.min(Math.log10(Math.max(bottom, DEPTH)), high - MIN_DECADES);
  const chartX = (index: number): number =>
    CHART_PAD + (index / Math.max(steps, 1)) * (CHART_W - CHART_PAD - 14);
  const chartY = (value: number): number =>
    CHART_PAD / 2 +
    ((high - Math.log10(value)) / (high - low)) * (CHART_H - CHART_PAD - CHART_PAD / 2);

  return (
    <figure className="mtb-plot">
      <svg
        viewBox={`0 0 ${CHART_W} ${CHART_H}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={label}
      >
        <g className="mtb-grid">
          {[0, 0.25, 0.5, 0.75, 1].map((part) => (
            <line
              key={part}
              x1={CHART_PAD}
              x2={CHART_W - 14}
              y1={CHART_PAD / 2 + part * (CHART_H - CHART_PAD - CHART_PAD / 2)}
              y2={CHART_PAD / 2 + part * (CHART_H - CHART_PAD - CHART_PAD / 2)}
            />
          ))}
        </g>
        <g className="gd-tick">
          <text x={CHART_PAD - 8} y={CHART_PAD / 2} textAnchor="end" dominantBaseline="central">
            {top.toExponential(0)}
          </text>
          <text
            x={CHART_PAD - 8}
            y={CHART_H - CHART_PAD}
            textAnchor="end"
            dominantBaseline="central"
          >
            {(10 ** low).toExponential(0)}
          </text>
          <text x={CHART_PAD} y={CHART_H - 10} textAnchor="middle">
            0
          </text>
          <text x={CHART_W - 14} y={CHART_H - 10} textAnchor="end">
            {steps}
          </text>
        </g>
        {runs.map((item) => (
          <path
            key={item.entry.id}
            className="gd-race"
            data-method={item.entry.id}
            d={item.values
              .map(
                (value, index) =>
                  `${index === 0 ? "M" : "L"}${chartX(index).toFixed(1)} ${chartY(value).toFixed(1)}`,
              )
              .join("")}
          />
        ))}
      </svg>
    </figure>
  );
}
