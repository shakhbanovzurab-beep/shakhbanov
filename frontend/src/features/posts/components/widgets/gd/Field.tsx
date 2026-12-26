"use client";

import { type ReactNode, useId } from "react";

import type { Curvature, Params, Sample } from "../../../lib/gd";

import { contours, PAD, px, py, round, VIEW, type Window } from "./geometry";

/**
 * Карта ландшафта потерь: линии уровня и траектории по ним.
 *
 * Оси здесь — параметры модели, а не данные, и это единственное, что читателю
 * приходится удержать в голове, чтобы картинка заработала. Дальше всё видно:
 * дно чаши отмечено, линии уровня показывают форму, траектория — куда пошёл
 * спуск.
 *
 * Общая часть вынесена, потому что три доски статьи рисуют одно и то же поле
 * и отличаются только тем, что по нему двигают: одна точка под управлением
 * читателя, четыре правила шага наперегонки или три размера батча.
 *
 * Всё, что рисуется по данным, обрезается рамкой. Линии уровня — эллипсы, и
 * внешние из них заведомо шире окна; без обрезки они разбегались бы по всему
 * холсту, перечёркивая подписи осей. Траектория обрезается по той же причине:
 * разошедшийся спуск уходит за край, и тянуть его через всю страницу незачем.
 */

const INNER = VIEW - PAD * 2;

export function Arrow({
  from,
  to,
  className,
}: {
  from: { x: number; y: number };
  to: { x: number; y: number };
  className: string;
}) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const length = Math.hypot(dx, dy);
  if (length < 1) return null;

  const head = Math.min(11, length * 0.42);
  const ux = dx / length;
  const uy = dy / length;
  const baseX = to.x - ux * head;
  const baseY = to.y - uy * head;
  const wing = head * 0.45;

  return (
    <g className={className}>
      <line x1={round(from.x)} y1={round(from.y)} x2={round(baseX)} y2={round(baseY)} />
      <polygon
        points={[
          `${round(to.x)},${round(to.y)}`,
          `${round(baseX - uy * wing)},${round(baseY + ux * wing)}`,
          `${round(baseX + uy * wing)},${round(baseY - ux * wing)}`,
        ].join(" ")}
      />
    </g>
  );
}

export type FieldProps = {
  readonly data: readonly Sample[];
  readonly curve: Curvature;
  readonly best: Params;
  readonly win: Window;
  readonly labels: { readonly w: string; readonly b: string; readonly bottom: string };
  readonly children: ReactNode;
};

/** Сетка, оси, подписи и линии уровня — всё, что не зависит от хода спуска. */
export function Field({ data, curve, best, win, labels, children }: FieldProps) {
  const rings = contours(data, curve, best, win);
  const clip = `gd-clip-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;

  return (
    <>
      <defs>
        <clipPath id={clip}>
          <rect x={PAD} y={PAD} width={INNER} height={INNER} />
        </clipPath>
      </defs>

      <g className="gd-ring" clipPath={`url(#${clip})`}>
        {rings.map((contour) => (
          <path key={contour.delta} d={contour.d} />
        ))}
      </g>

      <g className="gd-frame">
        <rect x={PAD} y={PAD} width={INNER} height={INNER} />
      </g>

      <g className="gd-axis-label">
        <text x={PAD + INNER / 2} y={VIEW - 8} textAnchor="middle">
          {labels.w}
        </text>
        <text x={12} y={PAD + INNER / 2} textAnchor="middle" transform={`rotate(-90 12 ${PAD + INNER / 2})`}>
          {labels.b}
        </text>
      </g>

      <g className="gd-tick">
        <text x={PAD} y={VIEW - 24} textAnchor="middle">
          {win.minW}
        </text>
        <text x={PAD + INNER} y={VIEW - 24} textAnchor="middle">
          {win.maxW}
        </text>
        <text x={PAD - 8} y={PAD + INNER} textAnchor="end" dominantBaseline="central">
          {win.minB}
        </text>
        <text x={PAD - 8} y={PAD} textAnchor="end" dominantBaseline="central">
          {win.maxB}
        </text>
      </g>

      <g className="gd-bottom">
        <circle cx={round(px(best.w, win))} cy={round(py(best.b, win))} r={6} />
        <line
          x1={round(px(best.w, win)) - 11}
          y1={round(py(best.b, win))}
          x2={round(px(best.w, win)) + 11}
          y2={round(py(best.b, win))}
        />
        <line
          x1={round(px(best.w, win))}
          y1={round(py(best.b, win)) - 11}
          x2={round(px(best.w, win))}
          y2={round(py(best.b, win)) + 11}
        />
        <title>{labels.bottom}</title>
      </g>

      <g clipPath={`url(#${clip})`}>{children}</g>
    </>
  );
}
