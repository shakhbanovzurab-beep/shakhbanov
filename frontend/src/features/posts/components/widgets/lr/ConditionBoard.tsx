"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { show } from "../../../lib/metrics";
import { condition, fit } from "../../../lib/regression";
import { correlated, resample } from "../../../lib/regression-random";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";
import { TEXT } from "./condition-text";

/**
 * Мультиколлинеарность: коэффициенты не ошибаются, они перестают держаться.
 *
 * Обычно про коррелирующие признаки говорят, что «модель становится хуже», и
 * это неверно почти во всём. Прогноз не портится вовсе. Портится другое:
 * отдельный коэффициент перестаёт быть определённым, потому что данные не
 * умеют отличить «прибавить к первому» от «прибавить ко второму».
 *
 * Показать это можно только повторением. Доска берёт одну и ту же выборку,
 * пересобирает её с возвращением и решает задачу заново — шестьдесят раз, — а
 * потом рисует все шестьдесят ответов в осях самих коэффициентов. При слабой
 * связи признаков получается плотное пятно вокруг истины. При сильной — длинная
 * полоса вдоль прямой β₁ + β₂ = 2: сумма держится намертво, слагаемые гуляют.
 *
 * Отсюда и вывод, которого нет в разборах: **мультиколлинеарность — это беда
 * интерпретации, а не предсказания.** А гребень, придавливая длину вектора,
 * стягивает полосу обратно в пятно, платя за это смещением.
 */

const VIEW = 440;
/** Поля слева больше прочих: там стоит повёрнутая подпись оси. */
const PAD = 52;
const PAD_LEFT = 74;
const INNER = VIEW - PAD - PAD_LEFT;

/**
 * Окно осей подобрано по замеру, а не на глаз: при связи 0.999 оценки
 * разбегаются до −3.3…2.2 по первому коэффициенту и до −0.2…5.4 по второму.
 * Более тесное окно срезало бы именно те точки, ради которых доска и стоит.
 */
const B_MIN = -3.6;
const B_MAX = 5.6;

function sb(value: number): number {
  return PAD_LEFT + ((value - B_MIN) / (B_MAX - B_MIN)) * INNER;
}

function sv(value: number): number {
  return PAD + (1 - (value - B_MIN) / (B_MAX - B_MIN)) * INNER;
}

/** Сколько раз пересобрать выборку. Меньше — пятно не читается, больше — зря. */
const DRAWS = 60;
const SIZE = 120;
const NOISE = 0.6;
const SEED = 20260921;

function spread(values: readonly number[]): number {
  const mean = values.reduce((total, value) => total + value, 0) / values.length;
  const variance =
    values.reduce((total, value) => total + (value - mean) ** 2, 0) / Math.max(values.length - 1, 1);
  return Math.sqrt(variance);
}

export function ConditionBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [corr, setCorr] = useState(0.3);
  const [ridge, setRidge] = useState(0);

  const study = useMemo(() => {
    const rows = correlated(SIZE, corr, NOISE, SEED);
    const draws: { a: number; b: number }[] = [];
    let error = 0;
    for (let i = 0; i < DRAWS; i += 1) {
      const result = fit(resample(rows, SEED + i * 977), ridge);
      if (result === null) continue;
      draws.push({ a: result.beta[1], b: result.beta[2] });
      // Ошибку меряем на исходной выборке: пересобранная видела сама себя.
      let sse = 0;
      for (const row of rows) {
        const hat = result.beta[0] + result.beta[1] * row.x[0] + result.beta[2] * row.x[1];
        sse += (row.y - hat) ** 2;
      }
      error += Math.sqrt(sse / rows.length);
    }
    return {
      draws,
      error: error / Math.max(draws.length, 1),
      cond: condition(rows),
    };
  }, [corr, ridge]);

  const spreadA = spread(study.draws.map((draw) => draw.a));
  const spreadSum = spread(study.draws.map((draw) => draw.a + draw.b));

  const verdict =
    ridge > 0.5
      ? t.ridged
      : spreadA > spreadSum * 3
        ? `${t.stretched} ${t.predicts}`
        : t.calm;

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot">
          <svg viewBox={`0 0 ${VIEW} ${VIEW}`} preserveAspectRatio="xMidYMid meet" role="img" aria-label={t.figure}>
            <g className="mtb-grid">
              {[-3, -1, 1, 3, 5].map((tick) => (
                <line key={`v${tick}`} x1={sb(tick)} x2={sb(tick)} y1={sv(B_MIN)} y2={sv(B_MAX)} />
              ))}
              {[-3, -1, 1, 3, 5].map((tick) => (
                <line key={`h${tick}`} x1={sb(B_MIN)} x2={sb(B_MAX)} y1={sv(tick)} y2={sv(tick)} />
              ))}
            </g>

            {/* Прямая постоянной суммы: вдоль неё данные почти не различают решения. */}
            <line
              className="lr-sum"
              x1={sb(B_MIN)}
              y1={sv(2 - B_MIN)}
              x2={sb(B_MAX)}
              y2={sv(2 - B_MAX)}
            />

            {study.draws.map((draw, index) => (
              <circle key={index} className="lr-draw" cx={sb(draw.a)} cy={sv(draw.b)} r={4} />
            ))}

            <g className="lr-truth">
              <circle cx={sb(1)} cy={sv(1)} r={7} />
              <line x1={sb(1) - 12} y1={sv(1)} x2={sb(1) + 12} y2={sv(1)} />
              <line x1={sb(1)} y1={sv(1) - 12} x2={sb(1)} y2={sv(1) + 12} />
              <title>{t.truth}</title>
            </g>

            <g className="mtb-tick">
              <text x={PAD_LEFT + INNER / 2} y={VIEW - 10} textAnchor="middle">
                {t.axisA}
              </text>
              <text
                x={16}
                y={PAD + INNER / 2}
                textAnchor="middle"
                transform={`rotate(-90 16 ${PAD + INNER / 2})`}
              >
                {t.axisB}
              </text>
              {[-3, 1, 5].map((tick) => (
                <text key={`tx${tick}`} x={sb(tick)} y={VIEW - PAD + 18} textAnchor="middle">
                  {tick}
                </text>
              ))}
              {[-3, 1, 5].map((tick) => (
                <text
                  key={`ty${tick}`}
                  x={PAD_LEFT - 10}
                  y={sv(tick)}
                  textAnchor="end"
                  dominantBaseline="central"
                >
                  {tick}
                </text>
              ))}
            </g>
          </svg>
        </figure>
        <p className="mtb-legend">
          <span className="mtb-key lr-key-draw">{t.keyDraw}</span>
          <span className="mtb-key lr-key-truth">{t.keyTruth}</span>
          <span className="mtb-key lr-key-sum">{t.keySum}</span>
        </p>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Slider
          id={`${ids}-corr`}
          label={t.corr}
          value={corr}
          display={corr.toFixed(3)}
          min={0}
          max={0.999}
          step={0.001}
          onChange={setCorr}
        />
        <Slider
          id={`${ids}-ridge`}
          label={t.ridge}
          value={ridge}
          display={ridge.toFixed(1)}
          min={0}
          max={40}
          step={0.5}
          onChange={setRidge}
        />
      </Controls>

      <Readout>
        <Cell label={t.condX} value={show(study.cond, 2)} />
        <Cell
          label={t.condG}
          value={show(study.cond * study.cond, 2)}
          hint={t.squared}
        />
        <Cell label={t.error} value={show(study.error, 3)} />
        <Cell
          label={t.spreadA}
          value={show(spreadA, 3)}
          tone={spreadA > spreadSum * 3 ? "warn" : undefined}
        />
        <Cell label={t.spreadSum} value={show(spreadSum, 3)} tone="lead" />
      </Readout>

      <Verdict tone={ridge > 0.5 ? "good" : spreadA > spreadSum * 3 ? "warn" : undefined}>
        {verdict}
      </Verdict>
    </Board>
  );
}
