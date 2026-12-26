"use client";

/** График виджета «градиентный спуск»: кривая потерь, след спуска, касательная. */

import { useMemo } from "react";

import {
  clampY,
  curvePath,
  type Descent,
  minima,
  round,
  sx,
  sy,
  tangentLength,
  TICKS_X,
  TICKS_Y,
  TRAIL_DOTS,
  VIEW_H,
  VIEW_W,
} from "../../lib/gradient-descent";
import type { Loss } from "../../lib/gradient-descent-losses";

// Сетка и оси не зависят от состояния — считаются один раз на модуль.
const GRID = (
  <g className="gdw-grid">
    {TICKS_X.map((x) => (
      <line key={`x${x}`} x1={sx(x)} x2={sx(x)} y1={0} y2={VIEW_H} />
    ))}
    {TICKS_Y.map((y) => (
      <line key={`y${y}`} x1={0} x2={VIEW_W} y1={sy(y)} y2={sy(y)} />
    ))}
  </g>
);

const AXES = (
  <g className="gdw-axes">
    <line x1={0} x2={VIEW_W} y1={sy(0)} y2={sy(0)} />
    <line x1={sx(0)} x2={sx(0)} y1={0} y2={VIEW_H} />
    {TICKS_X.flatMap((x) =>
      x === 0
        ? []
        : [
            <text key={`tx${x}`} x={sx(x)} y={sy(0) + 18} textAnchor="middle">
              {x}
            </text>,
          ],
    )}
    {TICKS_Y.flatMap((y) =>
      y === 0
        ? []
        : [
            <text key={`ty${y}`} x={sx(0) - 8} y={sy(y)} textAnchor="end" dominantBaseline="central">
              {y}
            </text>,
          ],
    )}
  </g>
);

/** Ландшафт потерь с точкой спуска, её следом и касательной в текущей точке. */
export function DescentPlot({
  loss,
  descent,
  gradient,
  value,
  label,
  minimum,
}: {
  readonly loss: Loss;
  readonly descent: Descent;
  readonly gradient: number;
  readonly value: number;
  readonly label: string;
  readonly minimum: string;
}) {
  const path = useMemo(() => curvePath(loss), [loss]);
  const pits = useMemo(() => minima(loss), [loss]);
  const height = clampY(value);
  const reach = tangentLength(gradient);

  // След прореживается для кружков, но линия рисуется по всем точкам: на
  // подходе к минимуму шаги мельчают, и именно это сгущение показывает,
  // как спуск замедляется у дна.
  const trail = descent.trail.map((b) => `${round(sx(b))},${round(sy(clampY(loss.f(b))))}`);
  const every = Math.max(1, Math.ceil(descent.trail.length / TRAIL_DOTS));

  return (
    <div className="gdw-plot">
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={label}
      >
        {GRID}
        {AXES}
        <path className="gdw-curve" d={path} />

        {pits.map((pit) => (
          <circle
            key={`pit${pit.x}`}
            className="gdw-pit"
            cx={round(sx(pit.x))}
            cy={round(sy(clampY(pit.y)))}
            r={6}
          >
            <title>{minimum}</title>
          </circle>
        ))}

        {trail.length > 1 ? <polyline className="gdw-trail" points={trail.join(" ")} /> : null}
        {descent.trail.flatMap((b, index) =>
          index % every === 0
            ? [
                <circle
                  key={`t${index}`}
                  className="gdw-trail-dot"
                  cx={round(sx(b))}
                  cy={round(sy(clampY(loss.f(b))))}
                  r={3}
                />,
              ]
            : [],
        )}

        <line
          className="gdw-drop"
          x1={round(sx(descent.b))}
          x2={round(sx(descent.b))}
          y1={round(sy(height))}
          y2={round(sy(0))}
        />
        <line
          className="gdw-tangent"
          x1={round(sx(descent.b - reach))}
          y1={round(sy(height - gradient * reach))}
          x2={round(sx(descent.b + reach))}
          y2={round(sy(height + gradient * reach))}
        />
        <circle className="gdw-point" cx={round(sx(descent.b))} cy={round(sy(height))} r={7} />
      </svg>
    </div>
  );
}
