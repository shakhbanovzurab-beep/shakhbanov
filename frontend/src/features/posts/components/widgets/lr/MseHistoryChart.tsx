"use client";

import { show } from "../../../lib/metrics";
import { BEST_MSE } from "./descent-math";

const CHART_W = 520;
const CHART_H = 220;
const CHART_PAD = 52;

/** Средний квадрат ошибки по итерациям спуска, шкала логарифмическая. */
export function MseHistoryChart({
  history,
  label,
}: {
  readonly history: readonly number[];
  readonly label: string;
}) {
  const top = history.length > 0 ? Math.max(...history) : 1;
  const floor = Math.max(BEST_MSE * 0.9, 1e-6);
  const cx = (index: number) =>
    CHART_PAD + (index / Math.max(history.length - 1, 1)) * (CHART_W - CHART_PAD - 16);
  const cy = (value: number) =>
    16 +
    ((Math.log10(Math.max(value, floor)) - Math.log10(top)) /
      (Math.log10(floor) - Math.log10(top))) *
      (CHART_H - CHART_PAD - 16);

  return (
    <figure className="mtb-plot">
      <svg
        viewBox={`0 0 ${CHART_W} ${CHART_H}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={label}
      >
        <g className="mtb-grid">
          {[0, 0.5, 1].map((part) => (
            <line
              key={part}
              x1={CHART_PAD}
              x2={CHART_W - 16}
              y1={16 + part * (CHART_H - CHART_PAD - 16)}
              y2={16 + part * (CHART_H - CHART_PAD - 16)}
            />
          ))}
        </g>
        {history.length > 1 ? (
          <path
            className="mtb-curve"
            d={history
              .map((value, index) => `${index === 0 ? "M" : "L"}${cx(index).toFixed(1)} ${cy(value).toFixed(1)}`)
              .join("")}
          />
        ) : null}
        <g className="mtb-tick">
          <text x={CHART_PAD - 8} y={20} textAnchor="end">
            {show(top, 1)}
          </text>
          <text x={CHART_PAD - 8} y={CHART_H - CHART_PAD} textAnchor="end">
            {show(floor, 1)}
          </text>
          <text x={CHART_PAD} y={CHART_H - 12} textAnchor="middle">
            0
          </text>
          <text x={CHART_W - 16} y={CHART_H - 12} textAnchor="end">
            {Math.max(history.length - 1, 0)}
          </text>
        </g>
      </svg>
    </figure>
  );
}
