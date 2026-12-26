"use client";

/** Фигуры на холсте урока: стрелка от клетки к клетке и бумажный самолётик. */

import { head, type Pt, r1, shaft, sx, sy } from "../../../lib/vectors";

export type Tone = "ink" | "accent" | "good" | "bad" | "ghost" | "dim";

type ArrowProps = {
  readonly span: number;
  readonly from: Pt;
  readonly to: Pt;
  readonly tone?: Tone;
  readonly label?: string;
  readonly dashed?: boolean;
};

/** Стрелка от клетки к клетке. Нулевой вектор рисуется точкой: рисовать нечего. */
export function Arrow({ span, from, to, tone = "ink", label, dashed = false }: ArrowProps) {
  const x1 = sx(span, from.x);
  const y1 = sy(span, from.y);
  const x2 = sx(span, to.x);
  const y2 = sy(span, to.y);
  const body = shaft(x1, y1, x2, y2);
  const tip = head(x1, y1, x2, y2);

  return (
    <g className={`sw-arrow sw-${tone}${dashed ? " sw-arrow-ghosted" : ""}`}>
      {tip === "" ? (
        <circle className="sw-arrow-dot" cx={r1(x1)} cy={r1(y1)} r={6} />
      ) : (
        <>
          <line x1={body.x1} y1={body.y1} x2={body.x2} y2={body.y2} />
          <polygon points={tip} />
        </>
      )}
      {label === undefined ? null : (
        <text className="sw-arrow-label" x={r1((x1 + x2) / 2 + 13)} y={r1((y1 + y2) / 2 - 11)}>
          {label}
        </text>
      )}
    </g>
  );
}

/**
 * Бумажный самолётик — тот самый, ради которого затевалась заставка.
 *
 * Нос смотрит вдоль курса, поэтому направление вектора видно даже там, где
 * стрелка ещё не нарисована: у фигуры есть перёд, и читатель это считывает
 * раньше, чем успевает посмотреть на подпись.
 */
export function Craft({
  span,
  at,
  heading,
  tone = "ink",
  label,
}: {
  readonly span: number;
  readonly at: Pt;
  /** Курс в радианах экрана. Ноль — вправо, растёт против часовой стрелки. */
  readonly heading: number;
  readonly tone?: Tone;
  readonly label?: string;
}) {
  const cx = r1(sx(span, at.x));
  const cy = r1(sy(span, at.y));
  const turn = r1((-heading * 180) / Math.PI);
  return (
    <g className={`sw-craft sw-${tone}`} transform={`translate(${cx} ${cy}) rotate(${turn})`}>
      <polygon className="sw-craft-body" points="15,0 -11,-10 -4,0 -11,10" />
      <polygon className="sw-craft-fold" points="15,0 -11,10 -4,0" />
      {label === undefined ? null : (
        <text className="sw-craft-label" transform={`rotate(${-turn})`} x={0} y={-18} textAnchor="middle">
          {label}
        </text>
      )}
    </g>
  );
}
