"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { curvature, gradient, loss, norm, optimum, type Params } from "../../../lib/gd";
import { advance, type Run, start } from "../../../lib/gd-steps";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";
import { useDraggable } from "../useDraggable";
import { Arrow, Field } from "./Field";
import { PAD, px, py, trailPath, VIEW } from "./geometry";
import { TEXT } from "./landscape-text";
import { CAP, SETUPS, Which } from "./landscape-setups";

/**
 * Ландшафт потерь, по которому читатель запускает спуск.
 *
 * Доска отвечает сразу на три вопроса, которые текстом держатся плохо.
 *
 * Первый — что нанесено на оси. Точку тянут по карте, и каждое её положение
 * является вариантом модели: сдвинули — изменились потери, а данные не
 * тронуты. Сказать это словами можно, поверить — только руками.
 *
 * Второй — куда указывает градиент. Сплошная стрелка стоит поперёк линии
 * уровня и смотрит **вверх** по склону, пунктирная — сам шаг, ровно против
 * неё и короче во столько раз, во сколько велит скорость обучения. Главную
 * поправку статьи видно как геометрический факт.
 *
 * Третий — откуда берётся вытянутая ложбина. Переключатель меняет не модель и
 * не метод, а одну-единственную вещь: центрирован признак или нет. Число
 * обусловленности на табло падает с сорока шести до полутора, и спуск из
 * зигзага превращается в прямую линию ко дну.
 *
 * Порог устойчивости на табло — не украшение. Он равен 2 / λmax и посчитан, а
 * не подобран: подведя к нему ползунок, читатель видит, что «слишком большая
 * скорость обучения» — это не оценка, а неравенство с конкретным числом.
 */

/** Длина стрелки градиента в единицах холста: направление важнее величины. */
const ARROW = 74;

export function LandscapeBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();

  const [which, setWhich] = useState<Which>("raw");
  const setup = SETUPS[which];
  const [rate, setRate] = useState(setup.rate);
  const [run, setRun] = useState<Run>(() => start(setup.from));
  const [running, setRunning] = useState(false);

  const { data, win } = setup;
  const curve = useMemo(() => curvature(data), [data]);
  const best = useMemo(() => optimum(data), [data]);
  const floor = useMemo(() => loss(data, best), [data, best]);

  // Хук перетаскивания говорит о точках холста (`x`, `y`), а спуск — о
  // параметрах модели (`w`, `b`). Перевод здесь один и на виду: это одна и
  // та же точка, названная на двух языках.
  const { point: handle, svgRef, dragging, reset, handlers } = useDraggable(
    { x: setup.from.w, y: setup.from.b },
    { minX: win.minW, maxX: win.maxW, minY: win.minB, maxY: win.maxB },
    { size: VIEW, pad: PAD },
    0.1,
  );
  const from = useMemo<Params>(() => ({ w: handle.x, b: handle.y }), [handle.x, handle.y]);

  // Ход спуска живёт в ref: кадр анимации отталкивается от результата
  // предыдущего шага, а не от того, что React успел закоммитить.
  const sim = useRef(run);
  const put = (next: Run) => {
    sim.current = next;
    setRun(next);
  };

  // Перетащили точку, сменили выборку — спуск начинается заново. Эффект, а
  // не обработчик: начальная точка приезжает из хука, и другого места, где
  // о её смене известно, нет.
  useEffect(() => {
    setRunning(false);
    sim.current = start(from);
    setRun(sim.current);
  }, [from]);

  useEffect(() => {
    if (!running) return undefined;

    let frame = requestAnimationFrame(function tick() {
      const next = advance(data, sim.current, "plain", rate);
      sim.current = next;
      setRun(next);
      if (next.outcome !== null || next.step >= CAP) {
        setRunning(false);
        return;
      }
      frame = requestAnimationFrame(tick);
    });

    return () => cancelAnimationFrame(frame);
  }, [running, rate, data]);

  const at = run.p;
  const g = gradient(data, at);
  const value = loss(data, at);
  const length = norm(g);
  const above = rate > curve.limit;

  // Стрелка градиента рисуется постоянной длины: важно направление, а её
  // величина уже стоит числом на табло. Иначе у дна она исчезает, а на
  // склоне вылезает за карту.
  const here = { x: px(at.w, win), y: py(at.b, win) };
  const unitX = length === 0 ? 0 : g.w / length;
  const unitY = length === 0 ? 0 : g.b / length;
  const up = {
    x: here.x + unitX * ARROW,
    // Ось b на холсте направлена вниз, поэтому знак меняется.
    y: here.y - unitY * ARROW,
  };
  const down = { x: px(at.w - rate * g.w, win), y: py(at.b - rate * g.b, win) };

  const verdict = above
    ? t.overLimit
    : run.outcome === "diverged"
      ? t.diverged
      : run.step >= CAP
        ? t.stalled
        : run.outcome === "settled" || (run.step > 0 && value - floor < 1e-6)
          ? which === "centred"
            ? t.settledRound
            : t.settledLong
          : run.step === 0
            ? t.ready
            : t.walking;

  const tone = above || run.outcome === "diverged" ? "warn" : run.outcome === null ? undefined : "good";

  return (
    <Board>
      <Stage>
        <figure className="mtb-plot gd-map">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${VIEW} ${VIEW}`}
            preserveAspectRatio="xMidYMid meet"
            tabIndex={0}
            aria-label={t.handle}
            data-dragging={dragging ? "" : undefined}
            {...handlers}
          >
            <Field
              data={data}
              curve={curve}
              best={best}
              win={win}
              labels={{ w: t.axisW, b: t.axisB, bottom: t.bottom }}
            >
              {run.trail.length > 1 ? (
                <path className="gd-trail" d={trailPath(run.trail, win)} />
              ) : null}

              <Arrow from={here} to={up} className="gd-uphill" />
              <Arrow from={here} to={down} className="gd-step" />

              <circle className="gd-start" cx={px(from.w, win)} cy={py(from.b, win)} r={5} />
              <circle className="gd-here" cx={here.x} cy={here.y} r={7} />
            </Field>
          </svg>
        </figure>
        <p className="mtb-legend">
          <span className="mtb-key gd-key-up">{t.legendUp}</span>
          <span className="mtb-key gd-key-step">{t.legendStep}</span>
        </p>
      </Stage>

      <Controls>
        <p className="mtb-hint">{t.hint}</p>
        <Presets
          label={t.setup}
          active={which}
          options={[
            { id: "raw" as Which, title: t.raw },
            { id: "centred" as Which, title: t.centred },
          ]}
          onPick={(id) => {
            setRunning(false);
            setWhich(id);
            setRate(SETUPS[id].rate);
            // Окно карты у выборок разное: оставленная на месте точка
            // оказалась бы за его краем.
            reset({ x: SETUPS[id].from.w, y: SETUPS[id].from.b });
          }}
        />
        <Slider
          id={`${ids}-rate`}
          label={t.rate}
          value={rate}
          display={rate.toFixed(3)}
          min={setup.rateStep}
          max={setup.rateMax}
          step={setup.rateStep}
          onChange={setRate}
        />
        <div className="mtb-presets gd-buttons">
          <button
            type="button"
            onClick={() => {
              if (running) {
                setRunning(false);
                return;
              }
              if (sim.current.outcome !== null || sim.current.step >= CAP) put(start(from));
              setRunning(true);
            }}
          >
            {running ? t.stop : t.run}
          </button>
          <button
            type="button"
            disabled={running || run.outcome !== null}
            onClick={() => put(advance(data, sim.current, "plain", rate))}
          >
            {t.step}
          </button>
          <button type="button" disabled={run.step === 0} onClick={() => put(start(from))}>
            {t.reset}
          </button>
        </div>
      </Controls>

      <Readout>
        <Cell label={t.iteration} value={String(run.step)} />
        <Cell label={t.where} value={`w = ${at.w.toFixed(3)} · b = ${at.b.toFixed(3)}`} />
        <Cell label={t.value} value={value.toFixed(4)} tone="lead" />
        <Cell label={t.slope} value={length.toFixed(4)} />
        <Cell label={t.kappa} value={curve.kappa.toFixed(1)} />
        <Cell
          label={t.limit}
          value={curve.limit.toFixed(4)}
          tone={above ? "warn" : undefined}
        />
      </Readout>

      <Verdict tone={tone}>{verdict}</Verdict>
    </Board>
  );
}
