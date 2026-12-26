"use client";

import { useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { condition, fit, type Row } from "../../../lib/regression";
import { circleStage, type Pair2, svd2 } from "../../../lib/regression-svd";
import { Board, Cell, Controls, Presets, Readout, Stage, Verdict } from "../parts";

/**
 * Что делает сингулярное разложение — на единичной окружности.
 *
 * Любая матрица действует на пространство одинаково устроенным образом:
 * поворот, растяжение по осям, ещё поворот. Окружность под таким действием
 * превращается в эллипс, и длины его полуосей — это и есть сингулярные числа.
 * Четыре панели показывают эти действия по очереди.
 *
 * Главное здесь — четвёртая панель, и она устроена так нарочно: форма от
 * последнего поворота не меняется вовсе. Всё искажение приходит от Σ, а
 * отношение её чисел — это число обусловленности, то самое, которое у Xᵀ·X
 * оказывается возведённым в квадрат. Разложение не «упрощает счёт»: оно
 * отделяет то, что искажает задачу, от того, что её только поворачивает.
 *
 * Выборки две, и переключатель между ними — половина смысла доски. У трёх
 * квартир эллипс вытянут в триста тридцать четыре раза, у двенадцати
 * студентов — в двадцать два, и разница видна глазом.
 */

const VIEW = 200;
const HALF = VIEW / 2;

const STAGES = [0, 1, 2, 3] as const;

/** Три квартиры из разбора нормальных уравнений: признак далеко от нуля. */
const FLATS: readonly Row[] = [
  { x: [50], y: 7 },
  { x: [60], y: 8 },
  { x: [80], y: 10 },
];

/** Двенадцать студентов: тот же вид матрицы, другой масштаб признака. */
const STUDENTS: readonly Row[] = [
  [7, 82.1], [4, 67.37], [8, 87.14], [5, 70.38], [7, 71.94], [10, 104.75],
  [3, 69.08], [7, 77.38], [8, 87.86], [5, 71.29], [4, 66.48], [8, 79.3],
].map(([x, y]) => ({ x: [x], y }));

/** Признак, приведённый к нулевому среднему и единичному разбросу. */
const SCALED: readonly Row[] = (() => {
  const xs = STUDENTS.map((row) => row.x[0]);
  const mean = xs.reduce((total, value) => total + value, 0) / xs.length;
  const spread = Math.sqrt(
    xs.reduce((total, value) => total + (value - mean) ** 2, 0) / xs.length,
  );
  return STUDENTS.map((row) => ({ x: [(row.x[0] - mean) / spread], y: row.y }));
})();

type Which = "flats" | "students" | "scaled";

const SETS: Record<Which, readonly Row[]> = {
  flats: FLATS,
  students: STUDENTS,
  scaled: SCALED,
};

const TEXT = {
  ru: {
    set: "Выборка",
    flats: "три квартиры",
    students: "двенадцать студентов",
    scaled: "они же, признак центрирован",
    s1: "① Единичная окружность",
    s2: "② Поворот Vᵀ",
    s3: "③ Растяжение Σ",
    s4: "④ Поворот U",
    sigma1: "σ₁ — длинная полуось",
    sigma2: "σ₂ — короткая полуось",
    kappa: "Вытянутость σ₁/σ₂",
    kappaGram: "Она же у XᵀX",
    beta: "Коэффициенты",
    figure: "Единичная окружность под действием сингулярного разложения",
    legend: "Пунктиром — исходная окружность, сплошной — то, во что она превратилась",
    hint: "Переключите выборку и посмотрите, как меняется вытянутость эллипса.",
    tight:
      "У этой выборки эллипс почти круглый: сингулярные числа близки, вытянутость около единицы. Задача хорошо обусловлена — малое изменение данных даёт малое изменение ответа, и считать её можно любым способом.",
    wide:
      "Эллипс вытянут в сотни раз. Вот что такое плохая обусловленность: по длинной оси матрица растягивает пространство сильно, по короткой — почти нет, и обратное действие по короткой оси усиливает любую погрешность во столько же раз. Обратите внимание на соседнее число: у XᵀX вытянутость — это квадрат, и именно поэтому нормальные уравнения через обращение матрицы теряют вдвое больше знаков.",
    medium:
      "Умеренная вытянутость. Разложение отделяет главное: искажает только Σ — панель ③. Панель ④ показывает поворот U, и форма на ней не меняется вовсе, лишь разворачивается. Поворот ничего не портит и ничего не стоит по точности; вся беда живёт в растяжении.",
  },
  en: {
    set: "Sample",
    flats: "three flats",
    students: "twelve students",
    scaled: "the same, feature centred",
    s1: "① The unit circle",
    s2: "② Rotation by Vᵀ",
    s3: "③ Stretching by Σ",
    s4: "④ Rotation by U",
    sigma1: "σ₁ — long semi-axis",
    sigma2: "σ₂ — short semi-axis",
    kappa: "Elongation σ₁/σ₂",
    kappaGram: "The same for XᵀX",
    beta: "Coefficients",
    figure: "The unit circle under the action of the singular value decomposition",
    legend: "Dashed — the original circle, solid — what it turned into",
    hint: "Switch the sample and watch the elongation of the ellipse change.",
    tight:
      "For this sample the ellipse is almost round: the singular values are close, the elongation near one. The problem is well conditioned — a small change in the data gives a small change in the answer, and any method will do.",
    wide:
      "The ellipse is hundreds of times long. That is what bad conditioning is: along the long axis the matrix stretches space a great deal, along the short one hardly at all, and undoing it along the short axis magnifies any error by just as much. Look at the number beside it: for XᵀX the elongation is the square, and that is exactly why normal equations solved by matrix inversion lose twice as many digits.",
    medium:
      "A moderate elongation. The decomposition separates what matters: only Σ distorts — panel ③. Panel ④ shows the rotation by U, and the shape on it does not change at all, it merely turns. A rotation spoils nothing and costs nothing in accuracy; all the trouble lives in the stretching.",
  },
} as const;

/** Путь по точкам, отмасштабированный так, чтобы эллипс поместился в панель. */
function draw(points: readonly Pair2[], scale: number): string {
  let out = "";
  for (const [x, y] of points) {
    out += `${out === "" ? "M" : "L"}${(HALF + x * scale).toFixed(1)} ${(HALF - y * scale).toFixed(1)}`;
  }
  return `${out}Z`;
}

const CIRCLE_POINTS = 160;

export function SvdBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const [which, setWhich] = useState<Which>("students");

  const rows = SETS[which];
  const svd = svd2(rows);
  const solved = fit(rows);

  // Каждая панель ужимается под свой размер: иначе на выборке с вытянутостью
  // в триста раз короткая полуось схлопнулась бы в невидимую линию.
  const panels = STAGES.map((stage) => {
    const points = circleStage(svd, stage, CIRCLE_POINTS);
    let reach = 0;
    for (const [x, y] of points) reach = Math.max(reach, Math.abs(x), Math.abs(y));
    const scale = ((VIEW / 2) * 0.82) / Math.max(reach, 1e-9);
    return { stage, d: draw(points, scale), base: draw(circleStage(svd, 0, CIRCLE_POINTS), scale) };
  });

  const verdict = svd.kappa > 50 ? t.wide : svd.kappa < 3 ? t.tight : t.medium;
  const names = [t.s1, t.s2, t.s3, t.s4];

  return (
    <Board>
      <Stage>
        <div className="mtb-curves lr-quartet">
          {panels.map((panel) => (
            <figure className="mtb-plot" key={panel.stage}>
              <figcaption>{names[panel.stage]}</figcaption>
              <svg
                viewBox={`0 0 ${VIEW} ${VIEW}`}
                preserveAspectRatio="xMidYMid meet"
                role="img"
                aria-label={`${names[panel.stage]}. ${t.figure}`}
              >
                <g className="mtb-grid">
                  <line x1={0} x2={VIEW} y1={HALF} y2={HALF} />
                  <line x1={HALF} x2={HALF} y1={0} y2={VIEW} />
                </g>
                {panel.stage === 0 ? null : <path className="lr-circle" d={panel.base} />}
                <path className="lr-ellipse" data-stage={panel.stage} d={panel.d} />
              </svg>
            </figure>
          ))}
        </div>
        <p className="mtb-legend">{t.legend}</p>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Presets
          label={t.set}
          active={which}
          options={[
            { id: "flats" as Which, title: t.flats },
            { id: "students" as Which, title: t.students },
            { id: "scaled" as Which, title: t.scaled },
          ]}
          onPick={setWhich}
        />
      </Controls>

      <Readout>
        <Cell label={t.sigma1} value={show(svd.s1, 3)} />
        <Cell label={t.sigma2} value={show(svd.s2, 3)} />
        <Cell label={t.kappa} value={show(svd.kappa, 1)} tone="lead" />
        <Cell
          label={t.kappaGram}
          value={show(condition(rows) ** 2, 0)}
          tone={svd.kappa > 50 ? "warn" : undefined}
        />
        <Cell
          label={t.beta}
          value={solved === null ? "—" : `${show(solved.beta[0], 2)} + ${show(solved.beta[1], 3)}·x`}
        />
      </Readout>

      <Verdict tone={svd.kappa > 50 ? "warn" : svd.kappa < 3 ? "good" : undefined}>{verdict}</Verdict>
    </Board>
  );
}
