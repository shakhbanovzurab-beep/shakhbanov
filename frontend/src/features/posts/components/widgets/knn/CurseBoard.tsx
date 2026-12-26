"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { contrast, show } from "../../../lib/knn";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";

/**
 * Что происходит с «близостью», когда признаков становится много.
 *
 * Проклятие размерности обычно объясняют словами про объём куба, и слова эти
 * ничего не меняют в голове читателя. Здесь оно меряется прямо: берутся
 * равномерные точки в кубе, считается расстояние от одной из них до
 * остальных, и показывается, во сколько раз дальний дальше ближнего.
 *
 * В двух измерениях дальний дальше ближнего в разы. К сотне признаков разница
 * тает: все точки оказываются примерно одинаково далеко, и слово «ближайший»
 * теряет содержание. Формула k-NN при этом не меняется и ни о чём не
 * предупреждает — она честно возвращает k ближайших из тех, что есть.
 */

const SIZE = 400;
const SEED = 20260921;

/** Размерности, по которым строится кривая. Шаг логарифмический: разница
 *  между 2 и 5 признаками интереснее, чем между 150 и 200. */
const DIMENSIONS = [2, 3, 4, 5, 7, 10, 15, 20, 30, 50, 75, 100, 150, 200] as const;

const VIEW_W = 520;
const VIEW_H = 260;
const PAD_L = 46;
const PAD_B = 34;
const TOP = 16;

const MAX_CONTRAST = 12;

function sx(dimension: number): number {
  const t = Math.log(dimension / 2) / Math.log(200 / 2);
  return PAD_L + t * (VIEW_W - PAD_L - 16);
}

function sy(value: number): number {
  const clamped = Math.min(value, MAX_CONTRAST);
  return VIEW_H - PAD_B - (clamped / MAX_CONTRAST) * (VIEW_H - PAD_B - TOP);
}

const TEXT = {
  ru: {
    dimension: "Сколько признаков",
    nearest: "Ближайший",
    farthest: "Дальний",
    ratio: "Во сколько раз дальний дальше",
    contrast: "Контраст",
    contrastHint: "(дальний − ближний) / ближний",
    figure: "Контраст расстояний в зависимости от числа признаков",
    axis: "признаков",
    verdictLow:
      "Признаков мало, и «ближайший» значит ровно то, что значит: дальний объект в разы дальше ближнего, между ними есть что различать. Здесь k-NN работает так, как о нём рассказывают.",
    verdictMid:
      "Контраст съёжился в несколько раз. Соседи всё ещё различимы, но запас прочности исчез: шум в одном-двух признаках уже способен поменять состав ближайших.",
    verdictHigh:
      "Ближний и дальний почти сравнялись — контраст меньше единицы означает, что дальний дальше ближнего менее чем вдвое. На четырёхстах точках это всё, что осталось от близости. k-NN об этом не сообщит: он вернёт k ближайших и не станет уточнять, что ближайшие ничем не выделяются.",
  },
  en: {
    dimension: "How many features",
    nearest: "Nearest",
    farthest: "Farthest",
    ratio: "How many times farther",
    contrast: "Contrast",
    contrastHint: "(farthest − nearest) / nearest",
    figure: "Distance contrast against the number of features",
    axis: "features",
    verdictLow:
      "Few features, and «nearest» means exactly what it says: the farthest object is several times farther than the nearest, there is something to tell apart. This is where k-NN works the way it is described.",
    verdictMid:
      "The contrast shrank several times over. Neighbours are still distinguishable, but the margin is gone: noise in one or two features can already change which objects are nearest.",
    verdictHigh:
      "Nearest and farthest have almost levelled — a contrast below one means the farthest is less than twice as far as the nearest. On four hundred points that is all that remains of closeness. k-NN will not report this: it returns the k nearest and will not mention that the nearest stand out by nothing.",
  },
} as const;

const GRID = (
  <g className="mtb-grid">
    {[0, 3, 6, 9, 12].map((tick) => (
      <line key={tick} x1={PAD_L} x2={VIEW_W - 16} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[0, 3, 6, 9, 12].map((tick) => (
      <text key={`y${tick}`} x={PAD_L - 8} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
    {[2, 10, 50, 200].map((tick) => (
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - PAD_B + 18} textAnchor="middle">
        {tick}
      </text>
    ))}
  </g>
);

export function CurseBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [dimension, setDimension] = useState(2);

  // Кривая считает четырнадцать выборок по четыреста точек: заметная работа,
  // и от положения ползунка она не зависит.
  const curve = useMemo(() => DIMENSIONS.map((d) => contrast(d, SIZE, SEED)), []);
  const current = useMemo(() => contrast(dimension, SIZE, SEED), [dimension]);

  const path = curve
    .map((point, index) => `${index === 0 ? "M" : "L"}${sx(point.dimension).toFixed(1)} ${sy(point.contrast).toFixed(1)}`)
    .join(" ");

  const note =
    current.contrast > 4 ? "verdictLow" : current.contrast > 1 ? "verdictMid" : "verdictHigh";

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot">
          <svg
            viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label={t.figure}
          >
            {GRID}
            {TICKS}
            <line
              className="mtb-axis"
              x1={PAD_L}
              x2={VIEW_W - 16}
              y1={sy(0)}
              y2={sy(0)}
            />
            <path className="mtb-curve" d={path} />
            <circle
              className="mtb-dot"
              cx={sx(current.dimension)}
              cy={sy(current.contrast)}
              r={6}
            />
            <text className="mtb-tick" x={VIEW_W - 16} y={VIEW_H - 6} textAnchor="end">
              {t.axis}
            </text>
          </svg>
        </figure>
      </Stage>

      <Controls>
        <Slider
          id={`${ids}-d`}
          label={t.dimension}
          value={dimension}
          display={String(dimension)}
          min={2}
          max={200}
          step={1}
          onChange={setDimension}
        />
      </Controls>

      <Readout>
        <Cell label={t.nearest} value={show(current.nearest)} />
        <Cell label={t.farthest} value={show(current.farthest)} />
        <Cell
          label={t.ratio}
          value={`×${show(current.farthest / current.nearest)}`}
        />
        <Cell
          label={t.contrast}
          value={show(current.contrast)}
          hint={t.contrastHint}
          tone="lead"
        />
      </Readout>

      <Verdict tone={note === "verdictLow" ? "good" : "warn"}>{t[note]}</Verdict>
    </Board>
  );
}
