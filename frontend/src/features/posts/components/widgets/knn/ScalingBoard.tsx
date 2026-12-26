"use client";

import { useId, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { neighbours, type Sample, show, standardize, vote } from "../../../lib/knn";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";
import { useDraggable } from "../useDraggable";
import { TEXT } from "./scaling-text";

/**
 * Одна выборка в двух системах координат: как есть и после стандартизации.
 *
 * Самое практичное, что можно сказать про k-NN, и то, о чём молчит
 * большинство разборов. Расстояние складывает разности по всем признакам как
 * есть, поэтому признак в рублях перевешивает признак в годах не содержанием,
 * а шкалой. Слева видно, что все отрезки до соседей идут почти горизонтально:
 * стаж в расчёте не участвует вовсе. Справа — та же выборка, те же формулы,
 * другие соседи и, на большинстве положений ползунков, другой ответ.
 */

/**
 * Двадцать заявок: доход в рублях и стаж в годах.
 *
 * Метка — одобрили кредит или нет. Разделение задано стажем: до семи лет
 * отказ, после — одобрение, и по доходу классы намеренно перемешаны. Пока
 * признаки в своих единицах, k-NN видит только доход и потому ошибается.
 */
const DATA: readonly Sample[] = [
  { x: 52_000, y: 1, label: 0 },
  { x: 48_000, y: 2, label: 0 },
  { x: 91_000, y: 2, label: 0 },
  { x: 63_000, y: 3, label: 0 },
  { x: 74_000, y: 3, label: 0 },
  { x: 55_000, y: 4, label: 0 },
  { x: 86_000, y: 4, label: 0 },
  { x: 69_000, y: 5, label: 0 },
  { x: 97_000, y: 5, label: 0 },
  { x: 58_000, y: 6, label: 0 },
  { x: 61_000, y: 11, label: 1 },
  { x: 95_000, y: 11, label: 1 },
  { x: 49_000, y: 12, label: 1 },
  { x: 83_000, y: 13, label: 1 },
  { x: 72_000, y: 13, label: 1 },
  { x: 54_000, y: 14, label: 1 },
  { x: 89_000, y: 15, label: 1 },
  { x: 66_000, y: 16, label: 1 },
  { x: 99_000, y: 17, label: 1 },
  { x: 57_000, y: 18, label: 1 },
];

const SCALED = standardize(DATA);

const VIEW = 260;
const PAD = 24;
const INNER = VIEW - PAD * 2;

/** Границы облака с небольшим запасом по краям. */
function span(values: readonly number[]): { min: number; max: number } {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const margin = (max - min) * 0.12;
  return { min: min - margin, max: max + margin };
}

const RAW_X = span(DATA.map((item) => item.x));
const RAW_Y = span(DATA.map((item) => item.y));
const FIT_X = span(SCALED.data.map((item) => item.x));
const FIT_Y = span(SCALED.data.map((item) => item.y));

function place(value: number, range: { min: number; max: number }): number {
  return PAD + ((value - range.min) / (range.max - range.min)) * INNER;
}

function lift(value: number, range: { min: number; max: number }): number {
  return VIEW - PAD - ((value - range.min) / (range.max - range.min)) * INNER;
}

type PanelProps = {
  readonly data: readonly Sample[];
  readonly query: { readonly x: number; readonly y: number };
  readonly xRange: { min: number; max: number };
  readonly yRange: { min: number; max: number };
  readonly k: number;
  readonly caption: string;
  readonly figure: string;
  readonly drag?: {
    readonly svgRef: React.RefObject<SVGSVGElement | null>;
    readonly label: string;
    readonly handlers: Record<string, unknown>;
  };
};

/** Одно облако точек с отрезками до k ближайших. */
function Panel({ data, query, xRange, yRange, k, caption, figure, drag }: PanelProps) {
  const found = neighbours(data, query, k, "euclidean");

  return (
    <figure className="mtb-plot">
      <figcaption>{caption}</figcaption>
      <svg
        ref={drag?.svgRef}
        viewBox={`0 0 ${VIEW} ${VIEW}`}
        preserveAspectRatio="xMidYMid meet"
        {...(drag === undefined
          ? { role: "img", "aria-label": figure }
          : { tabIndex: 0, "aria-label": drag.label, ...drag.handlers })}
      >
        {found.map((neighbour) => (
          <line
            key={`l${neighbour.index}`}
            className="knn-link"
            x1={place(query.x, xRange)}
            y1={lift(query.y, yRange)}
            x2={place(neighbour.sample.x, xRange)}
            y2={lift(neighbour.sample.y, yRange)}
          />
        ))}
        {data.map((sample, index) => (
          <circle
            key={`p${index}`}
            className="knn-point"
            data-label={sample.label}
            data-near={found.some((item) => item.index === index) ? "" : undefined}
            cx={place(sample.x, xRange)}
            cy={lift(sample.y, yRange)}
            r={found.some((item) => item.index === index) ? 7 : 5}
          />
        ))}
        <circle
          className="knn-query"
          cx={place(query.x, xRange)}
          cy={lift(query.y, yRange)}
          r={8}
        />
      </svg>
    </figure>
  );
}

export function ScalingBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [k, setK] = useState(5);
  // Тянут левый холст, в исходных единицах: рубли и годы. Правый повторяет
  // то же положение, пересчитанное теми же средним и разбросом, что и данные.
  const { point: rawQuery, svgRef, handlers } = useDraggable(
    { x: 70_000, y: 13 },
    { minX: RAW_X.min, maxX: RAW_X.max, minY: RAW_Y.min, maxY: RAW_Y.max },
    { size: VIEW, pad: PAD },
    500,
  );
  const fitQuery = {
    x: (rawQuery.x - SCALED.x.mean) / SCALED.x.deviation,
    y: (rawQuery.y - SCALED.y.mean) / SCALED.y.deviation,
  };

  const rawVote = vote(neighbours(DATA, rawQuery, k, "euclidean"), "uniform");
  const fitVote = vote(neighbours(SCALED.data, fitQuery, k, "euclidean"), "uniform");
  const name = (label: number | null) =>
    label === null ? "—" : label === 0 ? t.refused : t.approved;

  return (
    <Board>
      <Stage>
        <div className="mtb-curves">
          <Panel
            data={DATA}
            query={rawQuery}
            xRange={RAW_X}
            yRange={RAW_Y}
            k={k}
            caption={t.raw}
            figure={t.figureRaw}
            drag={{ svgRef, label: t.handle, handlers }}
          />
          <Panel
            data={SCALED.data}
            query={fitQuery}
            xRange={FIT_X}
            yRange={FIT_Y}
            k={k}
            caption={t.fitted}
            figure={t.figureFit}
          />
        </div>
        <p className="mtb-legend">
          <span className="mtb-key knn-key-0">{t.refused}</span>
          <span className="mtb-key knn-key-1">{t.approved}</span>
        </p>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Slider
          id={`${ids}-k`}
          label={t.k}
          value={k}
          display={String(k)}
          min={1}
          max={9}
          step={2}
          onChange={setK}
        />
      </Controls>

      <Readout>
        <Cell
          label={t.applicant}
          value={`${Math.round(rawQuery.x).toLocaleString(locale)} ${t.rub} · ${rawQuery.y.toFixed(0)} ${t.years}`}
        />
        <Cell
          label={t.answerRaw}
          value={name(rawVote.winner)}
          tone={rawVote.winner === fitVote.winner ? undefined : "warn"}
        />
        <Cell label={t.answerFit} value={name(fitVote.winner)} tone="lead" />
        <Cell
          label={t.votesRaw}
          value={`${show(rawVote.scores.get(0) ?? 0, 0)} : ${show(rawVote.scores.get(1) ?? 0, 0)}`}
        />
        <Cell
          label={t.votesFit}
          value={`${show(fitVote.scores.get(0) ?? 0, 0)} : ${show(fitVote.scores.get(1) ?? 0, 0)}`}
        />
      </Readout>

      <Verdict tone={rawVote.winner === fitVote.winner ? "good" : "warn"}>
        {rawVote.winner === fitVote.winner ? t.verdictSame : t.verdictDiffer}
      </Verdict>
    </Board>
  );
}
