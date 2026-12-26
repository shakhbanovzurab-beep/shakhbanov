"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { neighbours, regress, type Sample, show, type Weighting } from "../../../lib/knn";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { useDraggable } from "../useDraggable";
import { TEXT } from "./regression-text";

/**
 * k-NN в задаче регрессии: вместо голоса — среднее по соседям.
 *
 * Что здесь понятно только через взаимодействие. Во-первых, предсказание
 * k-NN — не кривая, а лесенка: между соседними точками выборки состав соседей
 * не меняется, и ответ стоит на месте. Во-вторых, за краем данных лесенка
 * превращается в горизонталь: экстраполировать k-NN не умеет вовсе, и это
 * видно сразу, стоит утащить точку вправо от последнего наблюдения.
 */

/**
 * Пятнадцать квартир: площадь и цена. Числа выписаны, а не сгенерированы.
 *
 * Справа от 80 м² намеренно пусто — там и видно, что модель упирается в
 * потолок и дальше отвечает константой.
 */
const DATA: readonly Sample[] = [
  { x: 28, y: 0, label: 3.6 },
  { x: 32, y: 0, label: 4.1 },
  { x: 35, y: 0, label: 4.0 },
  { x: 38, y: 0, label: 4.8 },
  { x: 42, y: 0, label: 5.3 },
  { x: 45, y: 0, label: 5.6 },
  { x: 48, y: 0, label: 6.4 },
  { x: 52, y: 0, label: 6.9 },
  { x: 55, y: 0, label: 6.7 },
  { x: 60, y: 0, label: 7.4 },
  { x: 64, y: 0, label: 8.3 },
  { x: 68, y: 0, label: 8.1 },
  { x: 72, y: 0, label: 9.0 },
  { x: 76, y: 0, label: 9.4 },
  { x: 80, y: 0, label: 9.9 },
];

const X_MIN = 20;
const X_MAX = 110;
const Y_MIN = 2;
const Y_MAX = 12;

const VIEW_W = 520;
const VIEW_H = 320;
const PAD = 44;

function sx(area: number): number {
  return PAD + ((area - X_MIN) / (X_MAX - X_MIN)) * (VIEW_W - PAD - 18);
}

function sy(price: number): number {
  return VIEW_H - PAD + 8 - ((price - Y_MIN) / (Y_MAX - Y_MIN)) * (VIEW_H - PAD - 10);
}

/** Сколько точек у кривой предсказания. Лесенка должна быть видна ступенями. */
const STEPS = 180;

const GRID = (
  <g className="mtb-grid">
    {[4, 6, 8, 10, 12].map((tick) => (
      <line key={`h${tick}`} x1={sx(X_MIN)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
    {[20, 40, 60, 80, 100].map((tick) => (
      <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[4, 6, 8, 10, 12].map((tick) => (
      <text key={`y${tick}`} x={PAD - 10} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
    {[20, 40, 60, 80, 100].map((tick) => (
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - 8} textAnchor="middle">
        {tick}
      </text>
    ))}
  </g>
);

/** Правее последнего наблюдения данных нет — там модель и упирается в потолок. */
const LAST = DATA[DATA.length - 1].x;

export function RegressionBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [k, setK] = useState(3);
  const [weighting, setWeighting] = useState<Weighting>("uniform");

  const { point: query, svgRef, dragging, handlers } = useDraggable(
    { x: 55, y: 0 },
    { minX: X_MIN, maxX: X_MAX, minY: 0, maxY: 0 },
    { size: VIEW_W, pad: PAD },
    1,
  );

  // Ступенчатая кривая прогноза. Зависит только от модели: положение точки
  // её не меняет, и пересчитывать на каждое движение мыши незачем.
  const curve = useMemo(() => {
    const points: string[] = [];
    for (let i = 0; i <= STEPS; i += 1) {
      const area = X_MIN + ((X_MAX - X_MIN) * i) / STEPS;
      const value = regress(DATA, { x: area, y: 0 }, k, "euclidean", weighting);
      if (value === null) continue;
      points.push(`${sx(area).toFixed(1)} ${sy(value).toFixed(1)}`);
    }
    return points.length > 1 ? `M${points.join(" L")}` : "";
  }, [k, weighting]);

  const found = neighbours(DATA, query, k, "euclidean");
  const predicted = regress(DATA, query, k, "euclidean", weighting);
  const prices = found.map((item) => item.sample.label);
  const spread = prices.length > 0 ? Math.max(...prices) - Math.min(...prices) : null;
  const outside = query.x > LAST;

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
            preserveAspectRatio="xMidYMid meet"
            tabIndex={0}
            aria-label={t.handle}
            data-dragging={dragging ? "" : undefined}
            {...handlers}
          >
            {GRID}
            {TICKS}
            {/* Граница известного: правее неё выборки нет. */}
            <line className="knn-edge" x1={sx(LAST)} x2={sx(LAST)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
            <path className="mtb-curve" d={curve} />

            {found.map((neighbour) => (
              <line
                key={`l${neighbour.index}`}
                className="knn-link"
                x1={sx(query.x)}
                y1={sy(predicted ?? Y_MIN)}
                x2={sx(neighbour.sample.x)}
                y2={sy(neighbour.sample.label)}
              />
            ))}

            {DATA.map((sample, index) => (
              <circle
                key={`p${index}`}
                className="knn-point"
                data-label="0"
                data-near={found.some((item) => item.index === index) ? "" : undefined}
                cx={sx(sample.x)}
                cy={sy(sample.label)}
                r={found.some((item) => item.index === index) ? 7 : 5}
              />
            ))}

            <circle className="knn-query" cx={sx(query.x)} cy={sy(predicted ?? Y_MIN)} r={8} />
          </svg>
        </figure>
      </Stage>

      <Controls>
        <Slider
          id={`${ids}-k`}
          label={t.k}
          value={k}
          display={String(k)}
          min={1}
          max={9}
          step={1}
          onChange={setK}
        />
        <Presets
          label={t.weighting}
          active={weighting}
          options={[
            { id: "uniform" as Weighting, title: t.uniform },
            { id: "distance" as Weighting, title: t.distance },
          ]}
          onPick={setWeighting}
        />
        <p className="mtb-hint">{t.hint}</p>
      </Controls>

      <Readout>
        <Cell label={t.area} value={`${query.x.toFixed(0)} ${t.sqm}`} />
        <Cell label={t.predicted} value={`${show(predicted)} ${t.mln}`} tone="lead" />
        <Cell label={t.nearest} value={`${show(found[0]?.sample.label ?? null, 1)} ${t.mln}`} />
        <Cell label={t.span} value={`${show(spread, 1)} ${t.mln}`} />
      </Readout>

      <Verdict tone={outside ? "warn" : "good"}>
        {outside ? t.verdictOutside : t.verdictInside}
      </Verdict>
    </Board>
  );
}
