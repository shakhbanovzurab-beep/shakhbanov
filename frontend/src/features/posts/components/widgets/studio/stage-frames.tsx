/** Сетка и оси холста урока: строятся один раз на каждый размер и дальше берутся из кэша. */

import { type ReactNode } from "react";
import { num, r1, sx, sy } from "../../../lib/vectors";

/** Сетка зависит только от `span`, а разных `span` в уроке пять. */
const SHEETS = new Map<number, ReactNode>();

function buildSheet(span: number): ReactNode {
  const lines: ReactNode[] = [];
  for (let i = -span; i <= span; i += 1) {
    lines.push(
      <line
        key={`v${i}`}
        x1={r1(sx(span, i))}
        x2={r1(sx(span, i))}
        y1={r1(sy(span, -span))}
        y2={r1(sy(span, span))}
      />,
    );
    lines.push(
      <line
        key={`h${i}`}
        x1={r1(sx(span, -span))}
        x2={r1(sx(span, span))}
        y1={r1(sy(span, i))}
        y2={r1(sy(span, i))}
      />,
    );
  }
  return <g className="sw-grid">{lines}</g>;
}

export function sheet(span: number): ReactNode {
  const cached = SHEETS.get(span);
  if (cached !== undefined) return cached;
  const built = buildSheet(span);
  SHEETS.set(span, built);
  return built;
}

const RULES = new Map<string, ReactNode>();

function buildRule(span: number, step: number): ReactNode {
  // Подписывается не каждая клетка: на телефоне соседние числа сливаются.
  const marks: ReactNode[] = [];
  for (let i = -span + 1; i <= span - 1; i += 1) {
    if (i === 0 || i % step !== 0) continue;
    marks.push(
      <text key={`x${i}`} x={r1(sx(span, i))} y={r1(sy(span, 0) + 16)} textAnchor="middle">
        {num(i)}
      </text>,
    );
    marks.push(
      <text
        key={`y${i}`}
        x={r1(sx(span, 0) - 7)}
        y={r1(sy(span, i))}
        textAnchor="end"
        dominantBaseline="central"
      >
        {num(i)}
      </text>,
    );
  }
  return <g className="sw-axes">{marks}</g>;
}

type ChartFrame = { readonly span: number; readonly step?: number; readonly names?: readonly [string, string] };

function buildAxes({ span, step = 2, names = ["x", "y"] }: ChartFrame): ReactNode {
  return (
    <>
      {sheet(span)}
      <g className="sw-axes">
        <line
          x1={r1(sx(span, -span))}
          x2={r1(sx(span, span))}
          y1={r1(sy(span, 0))}
          y2={r1(sy(span, 0))}
        />
        <line
          x1={r1(sx(span, 0))}
          x2={r1(sx(span, 0))}
          y1={r1(sy(span, -span))}
          y2={r1(sy(span, span))}
        />
        <text className="sw-axis-name" x={r1(sx(span, span))} y={r1(sy(span, 0) - 9)} textAnchor="end">
          {names[0]}
        </text>
        <text className="sw-axis-name" x={r1(sx(span, 0) + 9)} y={r1(sy(span, span) + 4)}>
          {names[1]}
        </text>
      </g>
      {buildRule(span, step)}
    </>
  );
}

export function axes(frame: ChartFrame): ReactNode {
  const key = `${frame.span}:${frame.step ?? 2}:${(frame.names ?? ["x", "y"]).join("")}`;
  const cached = RULES.get(key);
  if (cached !== undefined) return cached;
  const built = buildAxes(frame);
  RULES.set(key, built);
  return built;
}
