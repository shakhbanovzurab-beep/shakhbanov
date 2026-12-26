"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { areaUnder, averagePrecision, confuse, derive, logLoss, percent, prCurve, rocCurve, show } from "../../../lib/metrics";
import { sample } from "../../../lib/metrics-sample";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";
import { TEXT } from "./threshold-text";
import { AXIS_W, path, px, py } from "./threshold-geometry";
import { histogram } from "./score-bins";
import { ScoreHistogram } from "./ScoreHistogram";

/**
 * Порог, ROC и PR на одной выборке.
 *
 * Главный блок статьи, и единственный, который нельзя заменить текстом.
 * Читатель держит три ручки — доля положительных, различающая способность
 * модели, порог — и видит сразу четыре следствия: как разъезжаются гистограммы
 * баллов, как ползёт точка по ROC-кривой, как та же точка ползёт по PR-кривой
 * и что происходит с числами в табло.
 *
 * Закономерность, ради которой всё это собрано: ползунок доли положительных
 * почти не трогает ROC-AUC и обрушивает AP вместе с точностью. Прочитать это
 * во фразе «ROC-AUC инвариантен к балансу классов» можно, поверить — нет.
 */

// Размер выборки. Тысячи хватает, чтобы гистограмма была гладкой, а доля в
// один процент оставалась десятком объектов, а не одним.
const SIZE = 1000;
const SEED = 20260920;

/** Статическая сетка квадратного графика: от состояния не зависит. */
const GRID = (
  <g className="mtb-grid">
    {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
      <line key={`h${tick}`} x1={px(0)} x2={px(1)} y1={py(tick)} y2={py(tick)} />
    ))}
    {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
      <line key={`v${tick}`} x1={px(tick)} x2={px(tick)} y1={py(0)} y2={py(1)} />
    ))}
  </g>
);

export function ThresholdBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [prevalence, setPrevalence] = useState(0.3);
  const [separation, setSeparation] = useState(2.4);
  const [threshold, setThreshold] = useState(0.5);

  // Выборка и кривые зависят только от устройства данных. Порог их не трогает:
  // он выбирает точку на уже посчитанной кривой, а не строит новую.
  const data = useMemo(
    () => sample({ size: SIZE, prevalence, separation, seed: SEED }),
    [prevalence, separation],
  );
  const roc = useMemo(() => rocCurve(data), [data]);
  const pr = useMemo(() => prCurve(data), [data]);
  const auc = useMemo(() => areaUnder(roc), [roc]);
  const ap = useMemo(() => averagePrecision(data), [data]);
  const loss = useMemo(() => logLoss(data), [data]);
  const bars = useMemo(() => histogram(data), [data]);

  const counts = confuse(data, threshold);
  const scores = derive(counts);

  const note =
    separation < 0.4
      ? "verdictBlind"
      : prevalence <= 0.05
        ? "verdictRare"
        : scores.recall !== null && scores.recall < 0.4
          ? "verdictStrict"
          : scores.precision !== null && scores.recall !== null && scores.precision < scores.recall - 0.3
            ? "verdictLoose"
            : "verdictOk";

  return (
    <Board>
      <Stage>
        <ScoreHistogram
          bars={bars}
          threshold={threshold}
          caption={t.scores}
          label={t.scoreFigure}
          positives={t.positives}
          negatives={t.negatives}
        />

        <div className="mtb-curves">
          <figure className="mtb-plot">
            <figcaption>
              {t.roc} · {t.auc} = {show(auc)}
            </figcaption>
            <svg
              viewBox={`0 0 ${AXIS_W} ${AXIS_W}`}
              preserveAspectRatio="xMidYMid meet"
              role="img"
              aria-label={t.rocFigure}
            >
              {GRID}
              <line className="mtb-chance" x1={px(0)} y1={py(0)} x2={px(1)} y2={py(1)} />
              <path className="mtb-curve" d={path(roc)} />
              {scores.fpr === null || scores.recall === null ? null : (
                <circle className="mtb-dot" cx={px(scores.fpr)} cy={py(scores.recall)} r={5} />
              )}
              <text className="mtb-tick" x={px(0.5)} y={AXIS_W - 6} textAnchor="middle">
                FPR
              </text>
              <text className="mtb-tick" x={10} y={py(0.5)} transform={`rotate(-90 10 ${py(0.5)})`} textAnchor="middle">
                TPR
              </text>
            </svg>
          </figure>

          <figure className="mtb-plot">
            <figcaption>
              {t.pr} · {t.ap} = {show(ap)}
            </figcaption>
            <svg
              viewBox={`0 0 ${AXIS_W} ${AXIS_W}`}
              preserveAspectRatio="xMidYMid meet"
              role="img"
              aria-label={t.prFigure}
            >
              {GRID}
              <line className="mtb-chance" x1={px(0)} y1={py(prevalence)} x2={px(1)} y2={py(prevalence)}>
                <title>{t.baseline}</title>
              </line>
              <path className="mtb-curve" d={path(pr)} />
              {scores.precision === null || scores.recall === null ? null : (
                <circle className="mtb-dot" cx={px(scores.recall)} cy={py(scores.precision)} r={5} />
              )}
              <text className="mtb-tick" x={px(0.5)} y={AXIS_W - 6} textAnchor="middle">
                Recall
              </text>
              <text className="mtb-tick" x={10} y={py(0.5)} transform={`rotate(-90 10 ${py(0.5)})`} textAnchor="middle">
                Precision
              </text>
            </svg>
          </figure>
        </div>
      </Stage>

      <Controls>
        <Slider
          id={`${ids}-prevalence`}
          label={t.prevalence}
          value={prevalence}
          display={percent(prevalence, 1)}
          min={0.01}
          max={0.5}
          step={0.01}
          onChange={setPrevalence}
        />
        <Slider
          id={`${ids}-separation`}
          label={t.separation}
          value={separation}
          display={separation.toFixed(1)}
          min={0}
          max={5}
          step={0.1}
          onChange={setSeparation}
        />
        <Slider
          id={`${ids}-threshold`}
          label={t.threshold}
          value={threshold}
          display={threshold.toFixed(2)}
          min={0.01}
          max={0.99}
          step={0.01}
          onChange={setThreshold}
        />
      </Controls>

      <Readout>
        <Cell label={t.tp} value={counts.tp.toLocaleString(locale)} />
        <Cell label={t.fp} value={counts.fp.toLocaleString(locale)} />
        <Cell label={t.fn} value={counts.fn.toLocaleString(locale)} />
        <Cell label={t.tn} value={counts.tn.toLocaleString(locale)} />
        <Cell label={t.accuracy} value={percent(scores.accuracy)} />
        <Cell label={t.precision} value={percent(scores.precision)} tone="lead" />
        <Cell label={t.recall} value={percent(scores.recall)} tone="lead" />
        <Cell label={t.specificity} value={percent(scores.specificity)} />
        <Cell label={t.f1} value={show(scores.f1)} />
        <Cell label={t.mcc} value={show(scores.mcc)} />
        <Cell label={t.auc} value={show(auc)} hint={t.aucHint} />
        <Cell label={t.ap} value={show(ap)} hint={t.apHint} />
        <Cell label={t.logloss} value={show(loss)} hint={t.loglossHint} />
      </Readout>

      <Verdict tone={note === "verdictOk" ? "good" : "warn"}>{t[note]}</Verdict>
    </Board>
  );
}
