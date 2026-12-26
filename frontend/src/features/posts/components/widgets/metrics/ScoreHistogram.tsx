"use client";

/** Гистограмма баллов по классам доски «порог, ROC и PR». */

import { BINS } from "./score-bins";
import { PAD, PLOT_H, PLOT_W } from "./threshold-geometry";

/** Баллы положительных и отрицательных объектов и текущий порог поверх них. */
export function ScoreHistogram({
  bars,
  threshold,
  caption,
  label,
  positives,
  negatives,
}: {
  readonly bars: { readonly positive: readonly number[]; readonly negative: readonly number[]; readonly peak: number };
  readonly threshold: number;
  readonly caption: string;
  readonly label: string;
  readonly positives: string;
  readonly negatives: string;
}) {
  const barWidth = (PLOT_W - 2 * PAD) / BINS;
  const bar = (value: number) => (value / bars.peak) * (PLOT_H - PAD - 16);

  return (
    <figure className="mtb-plot">
      <figcaption>{caption}</figcaption>
      <svg
        viewBox={`0 0 ${PLOT_W} ${PLOT_H}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={label}
      >
        {bars.negative.map((value, index) => (
          <rect
            key={`n${index}`}
            className="mtb-bar-negative"
            x={PAD + index * barWidth}
            width={barWidth - 1}
            y={PLOT_H - 16 - bar(value)}
            height={bar(value)}
          />
        ))}
        {bars.positive.map((value, index) => (
          <rect
            key={`p${index}`}
            className="mtb-bar-positive"
            x={PAD + index * barWidth}
            width={barWidth - 1}
            y={PLOT_H - 16 - bar(value)}
            height={bar(value)}
          />
        ))}
        <line
          className="mtb-threshold"
          x1={PAD + threshold * (PLOT_W - 2 * PAD)}
          x2={PAD + threshold * (PLOT_W - 2 * PAD)}
          y1={8}
          y2={PLOT_H - 16}
        />
        <line className="mtb-axis" x1={PAD} x2={PLOT_W - PAD} y1={PLOT_H - 16} y2={PLOT_H - 16} />
        <text className="mtb-tick" x={PAD} y={PLOT_H - 3}>
          0
        </text>
        <text className="mtb-tick" x={PLOT_W - PAD} y={PLOT_H - 3} textAnchor="end">
          1
        </text>
      </svg>
      <p className="mtb-legend">
        <span className="mtb-key mtb-key-positive">{positives}</span>
        <span className="mtb-key mtb-key-negative">{negatives}</span>
      </p>
    </figure>
  );
}
