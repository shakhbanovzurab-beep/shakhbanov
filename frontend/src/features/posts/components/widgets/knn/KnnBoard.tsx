"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { boundary, type Metric, neighbours, show, vote, type Weighting } from "../../../lib/knn";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { useDraggable } from "../useDraggable";
import { TEXT } from "./knn-text";
import { DATA } from "./knn-data";

/**
 * Ядро статьи: соседи, голос и граница решения на одной картинке.
 *
 * Что здесь понятно только через взаимодействие. Во-первых, k — не настройка
 * точности, а ручка гладкости: при единице граница обрастает островками
 * вокруг каждой точки шума, при пятнадцати съедает целый угол своего класса.
 * Во-вторых, метрика меняет не «немного точность», а сам состав соседей: одни
 * и те же данные, один и тот же k, другой ответ. В-третьих, ничья при чётном
 * k — не редкость и не сбой, и видно, чем её разрешает вес по расстоянию.
 */

const BOUNDS = { minX: 0, maxX: 10, minY: 1.5, maxY: 9.5 };
const GRID_SIZE = 40;

const VIEW = 380;
// Поля у карты нулевые: заливка границы доходит до краёв блока, и белая рамка
// вокруг неё не нужна — она только отнимала место у самой карты. Запас по
// краям и так есть в данных: точки лежат в пределах 1…8.6 при границах 0…10.
const PAD = 0;
const INNER = VIEW;

function sx(x: number): number {
  return PAD + ((x - BOUNDS.minX) / (BOUNDS.maxX - BOUNDS.minX)) * INNER;
}

function sy(y: number): number {
  return VIEW - PAD - ((y - BOUNDS.minY) / (BOUNDS.maxY - BOUNDS.minY)) * INNER;
}

type PresetId = "one" | "three" | "seven" | "fifteen";

const PRESET_K: Record<PresetId, number> = { one: 1, three: 3, seven: 7, fifteen: 15 };

/** Статическая сетка: от состояния не зависит. */
const GRID = (
  <g className="mtb-grid">
    {[2, 4, 6, 8, 10].map((tick) => (
      <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(BOUNDS.minY)} y2={sy(BOUNDS.maxY)} />
    ))}
    {[2, 4, 6, 8].map((tick) => (
      <line key={`h${tick}`} x1={sx(BOUNDS.minX)} x2={sx(BOUNDS.maxX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

export function KnnBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [k, setK] = useState(3);
  const [metric, setMetric] = useState<Metric>("euclidean");
  const [weighting, setWeighting] = useState<Weighting>("uniform");
  const [showBoundary, setShowBoundary] = useState(true);
  const { point: query, svgRef, dragging, handlers } = useDraggable(
    { x: 4.8, y: 5.8 },
    BOUNDS,
    { size: VIEW, pad: PAD },
    0.2,
  );
  const found = neighbours(DATA, query, k, metric);
  const result = vote(found, weighting);

  // Карта решений — сорок на сорок предсказаний, то есть тысяча шестьсот
  // поисков соседей. Пересчитывается только когда меняется сама модель:
  // от положения нового объекта она не зависит.
  const grid = useMemo(
    () => (showBoundary ? boundary(DATA, BOUNDS, k, metric, weighting, GRID_SIZE) : null),
    [showBoundary, k, metric, weighting],
  );

  const cellW = INNER / GRID_SIZE;
  const cats = result.scores.get(0) ?? 0;
  const dogs = result.scores.get(1) ?? 0;

  const note =
    found.length > 0 && found[0].distance > 2.5
      ? "verdictEdge"
      : result.tied.length > 1
        ? "verdictTie"
        : k === 1
          ? "verdictOne"
          : k >= 13
            ? "verdictBig"
            : "verdictOk";

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot knn-map">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${VIEW} ${VIEW}`}
            preserveAspectRatio="xMidYMid meet"
            tabIndex={0}
            aria-label={t.handle}
            data-dragging={dragging ? "" : undefined}
            {...handlers}
          >
            {grid?.map((row, rowIndex) =>
              row.map((label, columnIndex) => (
                <rect
                  key={`c${rowIndex}-${columnIndex}`}
                  className="knn-cell"
                  data-label={label}
                  x={PAD + columnIndex * cellW}
                  y={VIEW - PAD - (rowIndex + 1) * cellW}
                  width={cellW + 0.5}
                  height={cellW + 0.5}
                />
              )),
            )}
            {GRID}

            {found.map((neighbour) => (
              <line
                key={`l${neighbour.index}`}
                className="knn-link"
                x1={sx(query.x)}
                y1={sy(query.y)}
                x2={sx(neighbour.sample.x)}
                y2={sy(neighbour.sample.y)}
              />
            ))}

            {DATA.map((sample, index) => (
              <circle
                key={`p${index}`}
                className="knn-point"
                data-label={sample.label}
                data-near={found.some((item) => item.index === index) ? "" : undefined}
                cx={sx(sample.x)}
                cy={sy(sample.y)}
                r={found.some((item) => item.index === index) ? 7 : 5}
              />
            ))}

            <circle className="knn-query" cx={sx(query.x)} cy={sy(query.y)} r={8} />
          </svg>
        </figure>
        {/* Легенда вне карты: карта выходит за подушку сцены, и подпись,
            оставшись внутри, уезжала бы вместе с ней к самому краю блока. */}
        <p className="mtb-legend">
          <span className="mtb-key knn-key-0">{t.cats}</span>
          <span className="mtb-key knn-key-1">{t.dogs}</span>
        </p>
      </Stage>

      <Controls>
        <Presets
          label={t.quick}
          active={(Object.keys(PRESET_K) as PresetId[]).find((id) => PRESET_K[id] === k) ?? null}
          options={(Object.keys(PRESET_K) as PresetId[]).map((id) => ({ id, title: t[id] }))}
          onPick={(id) => setK(PRESET_K[id])}
        />
        <Slider
          id={`${ids}-k`}
          label={t.k}
          value={k}
          display={String(k)}
          min={1}
          max={15}
          step={1}
          onChange={setK}
        />
        <Presets
          label={t.metric}
          active={metric}
          options={[
            { id: "euclidean" as Metric, title: t.euclidean },
            { id: "manhattan" as Metric, title: t.manhattan },
            { id: "chebyshev" as Metric, title: t.chebyshev },
          ]}
          onPick={setMetric}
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
        <Presets
          label={t.show}
          active={showBoundary ? "on" : "off"}
          options={[
            { id: "on" as const, title: t.boundary },
            { id: "off" as const, title: t.plain },
          ]}
          onPick={(id) => setShowBoundary(id === "on")}
        />
        <p className="mtb-hint">{t.hint}</p>
      </Controls>

      <Readout>
        <Cell
          label={t.answer}
          value={result.winner === null ? "—" : result.winner === 0 ? t.cats : t.dogs}
          tone="lead"
        />
        <Cell label={t.votes} value={`${show(cats)} : ${show(dogs)}`} hint={`${t.cats} : ${t.dogs}`} />
        <Cell label={t.nearest} value={show(found[0]?.distance ?? null)} />
        <Cell label={t.farthest} value={show(found[found.length - 1]?.distance ?? null)} />
        <Cell label={t.position} value={`${query.x.toFixed(1)} · ${query.y.toFixed(1)}`} />
      </Readout>

      <Verdict tone={note === "verdictOk" ? "good" : "warn"}>{t[note]}</Verdict>
    </Board>
  );
}
