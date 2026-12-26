"use client";

import { useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { fit, type Row } from "../../../lib/regression";
import { ANSCOMBE, correlation } from "../../../lib/regression-anscombe";
import { Board, Cell, Presets, Readout, Stage, Verdict } from "../parts";

/**
 * Квартет Анскомба: одни и те же числа, четыре разные картинки.
 *
 * Фрэнсис Анскомб придумал эти наборы в 1973 году ровно затем, чтобы показать
 * то, что иначе приходится принимать на веру: совпадающие средние, дисперсии,
 * корреляция, коэффициенты прямой и R² не означают, что данные похожи. У
 * первого набора прямая уместна; у второго зависимость квадратичная и прямая
 * ей не годится; у третьего всё на прямой, кроме одного выброса; у четвёртого
 * признак вообще не меняется, кроме одного наблюдения, которое в одиночку и
 * задаёт наклон.
 *
 * Табло здесь устроено наоборот обычному: оно не меняется при переключении
 * наборов, и в этом весь смысл. Меняется только рисунок.
 *
 * Знаков после запятой ровно два, и это не небрежность. Числа Анскомба
 * совпадают именно до второго знака — в третьем наклон у наборов расходится
 * (3.000 против 3.001), и показывать третий знак значило бы показывать шум
 * округления его же данных вместо того, ради чего они составлены.
 */

const VIEW = 260;
const PAD = 26;
const INNER = VIEW - PAD * 2;

const X_MIN = 2;
const X_MAX = 20;
const Y_MIN = 2;
const Y_MAX = 14;

function sx(value: number): number {
  return PAD + ((value - X_MIN) / (X_MAX - X_MIN)) * INNER;
}

function sy(value: number): number {
  return VIEW - PAD - ((value - Y_MIN) / (Y_MAX - Y_MIN)) * INNER;
}

const NAMES = {
  ru: {
    i: "I — прямая уместна",
    ii: "II — зависимость не прямая",
    iii: "III — один выброс по отклику",
    iv: "IV — всё решает одна точка",
  },
  en: {
    i: "I — a line fits",
    ii: "II — the relation is not a line",
    iii: "III — one outlier in the response",
    iv: "IV — a single point decides everything",
  },
} as const;

const TEXT = {
  ru: {
    set: "Набор",
    slope: "Наклон",
    intercept: "Свободный член",
    r2: "R²",
    corr: "Корреляция",
    meanX: "Среднее признака",
    figure: "Набор квартета Анскомба с построенной по нему прямой",
    all: "Все четыре сразу",
    one: "По одному",
    verdict:
      "Числа на табло не меняются при переключении наборов — и это не ошибка доски. У всех четырёх совпадают средние, дисперсии, корреляция, оба коэффициента прямой и R² до второго знака. А данные не похожи ничем: во втором наборе зависимость квадратичная и прямая ей не годится вовсе; в третьем все точки лежат на одной прямой, кроме единственного выброса, который уводит найденную; в четвёртом признак постоянен у десяти наблюдений из одиннадцати, и наклон целиком задаёт одиннадцатое. Уберите его — и наклона не станет вовсе, потому что считать его будет не по чему.",
    moral:
      "Отсюда правило, которое стоит дороже любой метрики: **на данные надо посмотреть.** R² = 0.67 не отличает первый набор от четвёртого, и ни одно число само по себе этого не сделает.",
  },
  en: {
    set: "Set",
    slope: "Slope",
    intercept: "Intercept",
    r2: "R²",
    corr: "Correlation",
    meanX: "Mean of the feature",
    figure: "A set of Anscombe's quartet with the line fitted to it",
    all: "All four at once",
    one: "One at a time",
    verdict:
      "The numbers on the panel do not change as you switch sets — and that is not a bug in the board. All four share the same means, variances, correlation, both line coefficients and R² to two decimals. Yet the data have nothing in common: in the second set the relation is quadratic and a line does not suit it at all; in the third every point lies on one line except a single outlier, which drags the fitted one away; in the fourth the feature is constant for ten of eleven observations, and the slope is set entirely by the eleventh. Remove it and there is no slope at all, because there is nothing left to compute it from.",
    moral:
      "Hence a rule worth more than any metric: **look at the data.** R² = 0.67 does not tell the first set from the fourth, and no single number ever will.",
  },
} as const;

function Panel({ set, caption, figure }: { set: readonly Row[]; caption: string; figure: string }) {
  const result = fit(set)!;
  const line = (x: number) => result.beta[0] + result.beta[1] * x;

  return (
    <figure className="mtb-plot">
      <figcaption>{caption}</figcaption>
      <svg viewBox={`0 0 ${VIEW} ${VIEW}`} preserveAspectRatio="xMidYMid meet" role="img" aria-label={figure}>
        <g className="mtb-grid">
          {[4, 8, 12, 16, 20].map((tick) => (
            <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
          ))}
          {[4, 8, 12].map((tick) => (
            <line key={`h${tick}`} x1={sx(X_MIN)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
          ))}
        </g>
        <line
          className="lr-line"
          x1={sx(X_MIN)}
          y1={sy(line(X_MIN))}
          x2={sx(X_MAX)}
          y2={sy(line(X_MAX))}
        />
        {set.map((row, index) => (
          <circle key={index} className="lr-point" cx={sx(row.x[0])} cy={sy(row.y)} r={4} />
        ))}
      </svg>
    </figure>
  );
}

export function AnscombeBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const names = NAMES[locale];
  const [only, setOnly] = useState<string | null>(null);

  const shown = only === null ? ANSCOMBE : ANSCOMBE.filter((set) => set.id === only);
  // Табло считается по показанному набору — и всё равно не меняется.
  const current = shown[0];
  const result = fit(current.points)!;

  return (
    <Board>
      <Stage>
        <div className="mtb-curves lr-quartet">
          {shown.map((set) => (
            <Panel
              key={set.id}
              set={set.points}
              caption={names[set.id as keyof typeof names]}
              figure={t.figure}
            />
          ))}
        </div>
        <div className="mtb-controls">
          <Presets
            label={t.set}
            active={only}
            options={[
              ...ANSCOMBE.map((set) => ({ id: set.id, title: set.id.toUpperCase() })),
              { id: "all", title: t.all },
            ]}
            onPick={(id) => setOnly(id === "all" ? null : id)}
          />
        </div>
      </Stage>

      <Readout>
        <Cell label={t.slope} value={show(result.beta[1], 2)} tone="lead" />
        <Cell label={t.intercept} value={show(result.beta[0], 2)} />
        <Cell label={t.r2} value={show(result.r2, 2)} />
        <Cell label={t.corr} value={show(correlation(current.points), 2)} />
        <Cell
          label={t.meanX}
          value={show(
            current.points.reduce((total, row) => total + row.x[0], 0) / current.points.length,
            2,
          )}
        />
      </Readout>

      <Verdict tone="warn">
        {t.verdict} {t.moral.replace(/\*\*/g, "")}
      </Verdict>
    </Board>
  );
}
