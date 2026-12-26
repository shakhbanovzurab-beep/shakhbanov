"use client";

import { useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { fit, type Row, solveSymmetric } from "../../../lib/regression";
import { Board, Cell, Controls, Readout, Stage, Verdict } from "../parts";
import { TEXT } from "./normal-text";

/**
 * Нормальные уравнения, собирающиеся на глазах.
 *
 * Читатель ставит точки щелчком, а формула под графиком перестраивается из
 * настоящих чисел этой выборки: матрица плана, её произведение само на себя,
 * решение. Смысл в том, что формула перестаёт быть строкой из учебника и
 * становится описанием того, что видно на холсте.
 *
 * Точки ставятся и мышью, и с клавиатуры. Второе не довесок: доска, которую
 * нельзя пройти без мыши, для части читателей просто не существует, а ставить
 * точки — это единственное, что здесь вообще можно делать. Прицел двигают
 * стрелки, Enter ставит или убирает точку под ним.
 *
 * Отдельно видно то, что текстом объясняется плохо. При одной точке решения
 * нет вовсе — через точку проходит бесконечно много прямых, и матрица
 * вырождена; доска так и говорит, вместо того чтобы выдать какие-то числа.
 * При двух прямая проходит ровно через обе, и сумма квадратов равна нулю:
 * минимизировать нечего. Метод наименьших квадратов начинается с третьей
 * точки, не лежащей на той же прямой.
 */

const VIEW = 440;
const PAD = 46;
const INNER = VIEW - PAD * 2;

const LO = 0;
const HI = 100;

function sp(value: number): number {
  return PAD + ((value - LO) / (HI - LO)) * INNER;
}

function sv(value: number): number {
  return PAD + (1 - (value - LO) / (HI - LO)) * INNER;
}

/** Точки, с которых доска открывается: три, не лежащие на одной прямой. */
const START: readonly Row[] = [
  { x: [20], y: 30 },
  { x: [50], y: 55 },
  { x: [80], y: 62 },
];

const GRID = (
  <g className="mtb-grid">
    {[0, 25, 50, 75, 100].map((tick) => (
      <line key={`v${tick}`} x1={sp(tick)} x2={sp(tick)} y1={sv(LO)} y2={sv(HI)} />
    ))}
    {[0, 25, 50, 75, 100].map((tick) => (
      <line key={`h${tick}`} x1={sp(LO)} x2={sp(HI)} y1={sv(tick)} y2={sv(tick)} />
    ))}
  </g>
);

/** Насколько близко к точке должен быть щелчок, чтобы считаться её удалением. */
const REACH = 4;
/** Шаг прицела по стрелке. */
const STEP = 2;

export function NormalBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const [rows, setRows] = useState<readonly Row[]>(START);
  const [cursor, setCursor] = useState({ x: 50, y: 50 });
  const svgRef = useRef<SVGSVGElement | null>(null);

  // Суммы, из которых складываются обе матрицы. Их же показываем на табло:
  // формула перестаёт быть отвлечённой, когда видно, из чего она собрана.
  let sumX = 0;
  let sumXX = 0;
  let sumY = 0;
  let sumXY = 0;
  for (const row of rows) {
    sumX += row.x[0];
    sumXX += row.x[0] * row.x[0];
    sumY += row.y;
    sumXY += row.x[0] * row.y;
  }

  const solved = fit(rows);
  const singular =
    solveSymmetric(
      [
        [rows.length, sumX],
        [sumX, sumXX],
      ],
      [sumY, sumXY],
    ) === null;

  const verdict = singular
    ? rows.length < 2
      ? t.empty
      : t.singular
    : solved !== null && solved.sse < 1e-9
      ? t.exact
      : t.working;

  /** Поставить точку или убрать ту, что уже стоит рядом. */
  const toggle = (px: number, py: number) => {
    if (px < LO || px > HI || py < LO || py > HI) return;
    const near = rows.findIndex((row) => Math.hypot(row.x[0] - px, row.y - py) < REACH);
    setRows(
      near >= 0
        ? rows.filter((_, index) => index !== near)
        : [...rows, { x: [Math.round(px * 10) / 10], y: Math.round(py * 10) / 10 }],
    );
  };

  const press = (event: React.KeyboardEvent<SVGSVGElement>) => {
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [-STEP, 0],
      ArrowRight: [STEP, 0],
      ArrowUp: [0, STEP],
      ArrowDown: [0, -STEP],
    };
    const move = moves[event.key];
    if (move !== undefined) {
      event.preventDefault();
      setCursor((at) => ({
        x: Math.min(Math.max(at.x + move[0], LO), HI),
        y: Math.min(Math.max(at.y + move[1], LO), HI),
      }));
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      toggle(cursor.x, cursor.y);
    }
  };

  const place = (event: React.MouseEvent<SVGSVGElement>) => {
    const svg = svgRef.current;
    if (svg === null) return;
    const box = svg.getBoundingClientRect();
    if (box.width === 0) return;
    const x = ((event.clientX - box.left) / box.width) * VIEW;
    const y = ((event.clientY - box.top) / box.height) * VIEW;
    const px = LO + ((x - PAD) / INNER) * (HI - LO);
    const py = LO + (1 - (y - PAD) / INNER) * (HI - LO);
    setCursor({ x: Math.min(Math.max(px, LO), HI), y: Math.min(Math.max(py, LO), HI) });
    toggle(px, py);
  };

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${VIEW} ${VIEW}`}
            preserveAspectRatio="xMidYMid meet"
            className="lr-canvas"
            tabIndex={0}
            role="application"
            aria-label={t.handle}
            onClick={place}
            onKeyDown={press}
          >
            {GRID}
            {solved === null ? null : (
              <line
                className="lr-line"
                x1={sp(LO)}
                y1={sv(solved.beta[0] + solved.beta[1] * LO)}
                x2={sp(HI)}
                y2={sv(solved.beta[0] + solved.beta[1] * HI)}
              />
            )}
            <g className="lr-cursor">
              <line x1={sp(cursor.x) - 9} y1={sv(cursor.y)} x2={sp(cursor.x) + 9} y2={sv(cursor.y)} />
              <line x1={sp(cursor.x)} y1={sv(cursor.y) - 9} x2={sp(cursor.x)} y2={sv(cursor.y) + 9} />
            </g>
            {rows.map((row, index) => (
              <circle
                key={`${row.x[0]}-${row.y}-${index}`}
                className="lr-point"
                cx={sp(row.x[0])}
                cy={sv(row.y)}
                r={5}
              />
            ))}
          </svg>
        </figure>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <div className="mtb-presets">
          <button type="button" onClick={() => setRows(START)}>
            {t.clear}
          </button>
        </div>
      </Controls>

      <Readout>
        <Cell label={t.count} value={String(rows.length)} />
        <Cell
          label={t.gram}
          value={`[${rows.length}, ${show(sumX, 1)}; ${show(sumX, 1)}, ${show(sumXX, 0)}]`}
        />
        <Cell label={t.moment} value={`[${show(sumY, 1)}; ${show(sumXY, 0)}]`} />
        <Cell
          label={t.b0}
          value={solved === null ? t.none : show(solved.beta[0], 2)}
          tone={solved === null ? "warn" : undefined}
        />
        <Cell
          label={t.b1}
          value={solved === null ? t.none : show(solved.beta[1], 3)}
          tone={solved === null ? "warn" : "lead"}
        />
        <Cell label={t.sse} value={solved === null ? t.none : show(solved.sse, 2)} />
      </Readout>

      <Verdict tone={singular ? "warn" : undefined}>{verdict}</Verdict>
    </Board>
  );
}
