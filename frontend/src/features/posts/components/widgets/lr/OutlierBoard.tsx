"use client";

import { useId, useMemo } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { at, fitLeastAbsolute, fitLeastSquares, type Line, type Point } from "../../../lib/metrics-regression";
import { Board, Cell, Controls, Readout, Stage, Verdict } from "../parts";
import { useDraggable } from "../useDraggable";

/**
 * Одна точка решает за всю прямую.
 *
 * Читатель тянет двенадцатого студента куда угодно и смотрит, как за ним
 * едет прямая наименьших квадратов — и как остаётся на месте прямая
 * наименьших модулей. Обе проведены по одним и тем же двенадцати точкам; вся
 * разница в том, чем меряется промах.
 *
 * Отсюда и вывод, который в разборах обычно подан как свойство данных, а на
 * деле является свойством выбранной функции потерь: **квадрат ошибки
 * предсказывает условное среднее, модуль — условную медиану.** Среднее
 * сдвигается за одним выбросом, медиана — нет. «Чувствительность линейной
 * регрессии к выбросам» — это не про линейность, а про квадрат.
 */

const VIEW_W = 560;
const VIEW_H = 400;
const PAD = 48;

const X_MIN = 0;
const X_MAX = 12;
const Y_MIN = 30;
const Y_MAX = 150;

function sx(hours: number): number {
  return PAD + ((hours - X_MIN) / (X_MAX - X_MIN)) * (VIEW_W - PAD - 20);
}

function sy(score: number): number {
  return VIEW_H - PAD - ((score - Y_MIN) / (Y_MAX - Y_MIN)) * (VIEW_H - PAD - 20);
}

/** Одиннадцать студентов на месте, двенадцатого тянет читатель. */
const FIXED: readonly Point[] = [
  { x: 7, y: 82.1 },
  { x: 4, y: 67.37 },
  { x: 8, y: 87.14 },
  { x: 5, y: 70.38 },
  { x: 7, y: 71.94 },
  { x: 3, y: 69.08 },
  { x: 7, y: 77.38 },
  { x: 8, y: 87.86 },
  { x: 5, y: 71.29 },
  { x: 4, y: 66.48 },
  { x: 8, y: 79.3 },
];

/** Исходное место двенадцатого: он и в настоящих данных стоял здесь. */
const HOME: Point = { x: 10, y: 104.75 };

const TEXT = {
  ru: {
    hint: "Перетащите выделенную точку по полю. С клавиатуры: фокус на поле и стрелки.",
    handle: "Двенадцатый студент: перетаскивайте мышью или двигайте стрелками",
    figure: "Двенадцать студентов и две прямые: по квадратам и по модулям",
    keySquares: "по квадратам (МНК)",
    keyAbsolute: "по модулям (МНМ)",
    where: "Двенадцатый студент",
    hours: "ч",
    points: "б",
    squares: "Наклон по квадратам",
    absolute: "Наклон по модулям",
    drift: "Разница наклонов",
    lever: "Плечо точки",
    calm: "Прямые разошлись немного — и это уже кое-что говорит. Точка стоит там, где стояла в настоящих данных, у правого края по часам, и даже так она влиятельна: наклон по квадратам 4.74, по модулям 5.17. Утащите её вверх или вниз, и разница вырастет в разы.",
    pulled:
      "Прямая по квадратам поехала за точкой, прямая по модулям осталась на месте. Обе построены по одним и тем же двенадцати наблюдениям; вся разница в том, чем меряется промах. Квадрат ошибки предсказывает условное среднее, модуль — условную медиану: среднее сдвигается за одним выбросом, медиана — нет.",
    leverage:
      "Точка ушла к краю по горизонтали, и здесь она стоит дороже всего. Далёкий по признаку объект имеет большое плечо: он один поворачивает прямую сильнее, чем несколько объектов в середине облака. Выброс по отклику портит предсказание, выброс по признаку — наклон, и это разные беды.",
  },
  en: {
    hint: "Drag the highlighted point around the field. From the keyboard: focus the field and use the arrows.",
    handle: "The twelfth student: drag with the mouse or move with the arrow keys",
    figure: "Twelve students and two lines: by squares and by absolute values",
    keySquares: "by squares (OLS)",
    keyAbsolute: "by absolute values (LAD)",
    where: "The twelfth student",
    hours: "h",
    points: "pts",
    squares: "Slope by squares",
    absolute: "Slope by absolute values",
    drift: "Difference in slopes",
    lever: "Leverage of the point",
    calm: "The lines differ a little — and that already says something. The point sits where it sat in the real data, at the right edge by hours, and even so it is influential: the slope by squares is 4.74, by absolute values 5.17. Drag it up or down and the difference grows severalfold.",
    pulled:
      "The squares line followed the point, the absolute line stayed put. Both are built on the same twelve observations; the whole difference is how a miss is measured. Squared error predicts the conditional mean, absolute error the conditional median: a mean shifts after one outlier, a median does not.",
    leverage:
      "The point has moved to the edge horizontally, and here it costs the most. An object far along the feature has high leverage: alone it turns the line more than several objects in the middle of the cloud. An outlier in the response spoils the prediction, an outlier in the feature spoils the slope, and those are different troubles.",
  },
} as const;

const GRID = (
  <g className="mtb-grid">
    {[0, 3, 6, 9, 12].map((tick) => (
      <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
    ))}
    {[30, 60, 90, 120, 150].map((tick) => (
      <line key={`h${tick}`} x1={sx(X_MIN)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[0, 3, 6, 9, 12].map((tick) => (
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - PAD + 20} textAnchor="middle">
        {tick}
      </text>
    ))}
    {[30, 60, 90, 120, 150].map((tick) => (
      <text key={`y${tick}`} x={PAD - 10} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
  </g>
);

/** Наклон по квадратам в исходном положении точки: от него и считается сдвиг. */
const HOME_SLOPE = 4.740822;

/** Среднее и разброс признака по одиннадцати неподвижным точкам. */
const MEAN_X = FIXED.reduce((total, point) => total + point.x, 0) / FIXED.length;
const SPREAD_X = Math.sqrt(
  FIXED.reduce((total, point) => total + (point.x - MEAN_X) ** 2, 0) / FIXED.length,
);

export function OutlierBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  useId();

  const { point: loose, svgRef, dragging, handlers } = useDraggable(
    { x: HOME.x, y: HOME.y },
    { minX: X_MIN + 0.4, maxX: X_MAX - 0.4, minY: Y_MIN + 3, maxY: Y_MAX - 3 },
    { size: VIEW_W, pad: PAD },
    0.2,
  );

  const points = useMemo<Point[]>(() => [...FIXED, { x: loose.x, y: loose.y }], [loose]);
  const squares = fitLeastSquares(points) as Line;
  const absolute = useMemo(() => fitLeastAbsolute(points) as Line, [points]);

  const drift = Math.abs(squares.slope - absolute.slope);
  // Плечо в размахах признака: насколько точка ушла от середины облака.
  const leverage = Math.abs(loose.x - MEAN_X) / SPREAD_X;

  // Пороги сняты с замера, а не выбраны на глаз. В исходном положении точки
  // наклоны уже расходятся на 0.42: двенадцатый студент стоит у края по
  // часам, и плечо у него 2.28. Поэтому одного плеча для предупреждения мало
  // — нужно, чтобы прямая по квадратам при этом заметно уехала от исходной.
  const swing = Math.abs(squares.slope - HOME_SLOPE);
  const heavy = leverage > 1.8 && swing > 1.5;
  const pulled = drift > 0.9;
  const verdict = heavy ? t.leverage : pulled ? t.pulled : t.calm;
  // Цвет ячеек берётся из тех же порогов, что и вердикт. Иначе табло кричит
  // красным ровно там, где текст под ним говорит, что всё в порядке.
  const tone = heavy || pulled ? "warn" : undefined;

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

            <line
              className="lr-line"
              data-loss="squares"
              x1={sx(X_MIN)}
              y1={sy(at(squares, X_MIN))}
              x2={sx(X_MAX)}
              y2={sy(at(squares, X_MAX))}
            />
            <line
              className="lr-line"
              data-loss="absolute"
              x1={sx(X_MIN)}
              y1={sy(at(absolute, X_MIN))}
              x2={sx(X_MAX)}
              y2={sy(at(absolute, X_MAX))}
            />

            {FIXED.map((point, index) => (
              <circle key={`p${index}`} className="lr-point" cx={sx(point.x)} cy={sy(point.y)} r={5} />
            ))}
            <circle className="lr-loose" cx={sx(loose.x)} cy={sy(loose.y)} r={8} />
          </svg>
        </figure>
        <p className="mtb-legend">
          <span className="mtb-key lr-key-squares">{t.keySquares}</span>
          <span className="mtb-key lr-key-absolute">{t.keyAbsolute}</span>
        </p>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
      </Controls>

      <Readout>
        <Cell label={t.where} value={`${loose.x.toFixed(1)} ${t.hours} · ${loose.y.toFixed(0)} ${t.points}`} />
        <Cell label={t.squares} value={show(squares.slope, 2)} tone="lead" />
        <Cell label={t.absolute} value={show(absolute.slope, 2)} />
        <Cell label={t.drift} value={show(drift, 2)} tone={pulled ? "warn" : undefined} />
        <Cell label={t.lever} value={show(leverage, 2)} tone={heavy ? "warn" : undefined} />
      </Readout>

      <Verdict tone={tone}>{verdict}</Verdict>
    </Board>
  );
}
