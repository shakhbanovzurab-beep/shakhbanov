"use client";

import { useState } from "react";

import type { Locale } from "@/shared/api/types";

import { stream } from "../../../lib/regression-random";
import { Board, Cell, Controls, Presets, Readout, Stage, Verdict } from "../parts";

import { TEXT } from "./kinds-text";

/**
 * Четыре вида модели на одних и тех же квартирах.
 *
 * Один признак бинарный, один непрерывный, оба сразу, оба с взаимодействием.
 * Числа взяты из прежней версии статьи и оставлены как есть: они подобраны
 * так, что видно главное — **коэффициент меняется от того, что ещё стоит в
 * модели.**
 *
 * Балкон в одиночку даёт 2.1 млн разницы. Он же рядом с площадью — уже 0.85
 * млн, потому что часть разницы объяснялась тем, что квартиры с балконом
 * крупнее. Это не ошибка и не «уточнение»: два числа отвечают на два разных
 * вопроса, и путать их — самая дорогая ошибка чтения коэффициентов.
 *
 * Четвёртая вкладка показывает то, чего первые три не умеют вовсе: при
 * взаимодействии у групп различаются не только уровни, но и наклоны, а
 * главный эффект балкона (−1.5 млн) перестаёт что-либо означать сам по себе.
 */

const VIEW_W = 520;
const VIEW_H = 330;
const PAD = 58;

const X_MIN = 20;
const X_MAX = 120;
const Y_MIN = 0;
const Y_MAX = 30;

function sx(area: number): number {
  return PAD + ((area - X_MIN) / (X_MAX - X_MIN)) * (VIEW_W - PAD - 20);
}

function sy(price: number): number {
  return VIEW_H - PAD - ((price - Y_MIN) / (Y_MAX - Y_MIN)) * (VIEW_H - PAD - 20);
}

type Kind = "binary" | "continuous" | "multi" | "interaction";

/**
 * Сорок квартир: площадь, балкон и цена в миллионах.
 *
 * Собраны по модели со взаимодействием — той самой, что показана на
 * четвёртой вкладке, — чтобы все четыре модели подгонялись к одним данным, а
 * не каждая к своим. Квартиры с балконом в среднем крупнее: именно из-за
 * этого коэффициент балкона и меняется при добавлении площади.
 */
const FLATS = (() => {
  const next = stream(20260921);
  const rows: { area: number; balcony: 0 | 1; price: number }[] = [];
  for (let i = 0; i < 40; i += 1) {
    const balcony: 0 | 1 = i % 2 === 0 ? 0 : 1;
    // С балконом квартиры крупнее — отсюда и вся путаница с коэффициентом.
    const area = (balcony === 1 ? 55 : 35) + next() * 45;
    const price = 3.2 + 0.16 * area - 1.5 * balcony + 0.035 * area * balcony + (next() - 0.5) * 2.4;
    rows.push({ area: Math.round(area * 10) / 10, balcony, price: Math.round(price * 100) / 100 });
  }
  return rows;
})();

/** Прямая модели для заданной группы: возвращает цену по площади. */
function priceOf(kind: Kind, area: number, balcony: 0 | 1): number {
  if (kind === "binary") return 8.5 + 2.1 * balcony;
  if (kind === "continuous") return 2.8 + 0.185 * area;
  if (kind === "multi") return 2.5 + 0.175 * area + 0.85 * balcony;
  return 3.2 + 0.16 * area - 1.5 * balcony + 0.035 * area * balcony;
}

const GRID = (
  <g className="mtb-grid">
    {[20, 45, 70, 95, 120].map((tick) => (
      <line key={`v${tick}`} x1={sx(tick)} x2={sx(tick)} y1={sy(Y_MIN)} y2={sy(Y_MAX)} />
    ))}
    {[0, 10, 20, 30].map((tick) => (
      <line key={`h${tick}`} x1={sx(X_MIN)} x2={sx(X_MAX)} y1={sy(tick)} y2={sy(tick)} />
    ))}
  </g>
);

const TICKS = (
  <g className="mtb-tick">
    {[20, 45, 70, 95, 120].map((tick) => (
      <text key={`x${tick}`} x={sx(tick)} y={VIEW_H - PAD + 18} textAnchor="middle">
        {tick}
      </text>
    ))}
    {[0, 10, 20, 30].map((tick) => (
      <text key={`y${tick}`} x={PAD - 10} y={sy(tick)} textAnchor="end" dominantBaseline="central">
        {tick}
      </text>
    ))}
  </g>
);

export function KindsBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const [kind, setKind] = useState<Kind>("binary");

  const formula = { binary: t.fBinary, continuous: t.fCont, multi: t.fMulti, interaction: t.fInter }[kind];
  const reads = { binary: t.rBinary, continuous: t.rCont, multi: t.rMulti, interaction: t.rInter }[kind];
  const verdict = { binary: t.vBinary, continuous: t.vCont, multi: t.vMulti, interaction: t.vInter }[kind];
  const balcony = { binary: "2.10", continuous: "—", multi: "0.85", interaction: t.balconyMixed }[kind];
  const perMetre = { binary: "—", continuous: "0.185", multi: "0.175", interaction: "0.160 / 0.195" }[kind];

  // Непрерывная модель балкон не различает, поэтому прямая у неё одна.
  const groups: readonly (0 | 1)[] = kind === "continuous" ? [0] : [0, 1];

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
            {groups.map((balconyValue) => (
              <line
                key={`l${balconyValue}`}
                className="lr-line"
                data-group={balconyValue}
                x1={sx(X_MIN)}
                y1={sy(priceOf(kind, X_MIN, balconyValue))}
                x2={sx(X_MAX)}
                y2={sy(priceOf(kind, X_MAX, balconyValue))}
              />
            ))}
            {FLATS.map((flat, index) => (
              <circle
                key={`p${index}`}
                className="lr-point"
                data-group={flat.balcony}
                cx={sx(flat.area)}
                cy={sy(flat.price)}
                r={5}
              />
            ))}
          </svg>
        </figure>
        <p className="mtb-legend">
          <span className="mtb-key lr-key-no">{t.keyNo}</span>
          <span className="mtb-key lr-key-yes">{t.keyYes}</span>
        </p>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Presets
          label={t.kind}
          active={kind}
          options={[
            { id: "binary" as Kind, title: t.binary },
            { id: "continuous" as Kind, title: t.continuous },
            { id: "multi" as Kind, title: t.multi },
            { id: "interaction" as Kind, title: t.interaction },
          ]}
          onPick={setKind}
        />
      </Controls>

      <Readout>
        <Cell label={t.formula} value={formula} />
        <Cell label={t.balcony} value={balcony} tone="lead" />
        <Cell label={t.area} value={perMetre} />
        <Cell label={t.reads} value={reads} tone={kind === "interaction" ? "warn" : undefined} />
      </Readout>

      <Verdict tone={kind === "multi" ? "good" : kind === "interaction" ? "warn" : undefined}>
        {verdict}
      </Verdict>
    </Board>
  );
}
