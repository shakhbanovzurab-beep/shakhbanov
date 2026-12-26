"use client";

import { useEffect, useId, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { advance, begin, X_MAX, X_MIN } from "../../lib/gradient-descent";
import { BY_ID, GROUPS, NONCONVEX } from "../../lib/gradient-descent-losses";
import { DescentPlot } from "./DescentPlot";
import { LABELS } from "./gradient-descent-text";
import { DEFAULT_B0, DEFAULT_ETA, ETA_MAX, ETA_MIN, readLossId, readNumber } from "./gradient-descent-options";

/**
 * Градиентный спуск по одномерному ландшафту потерь.
 *
 * Читатель выбирает функцию потерь, ставит начальную точку и скорость
 * обучения, а затем смотрит, как алгоритм катится по склону: точка идёт
 * против градиента, касательная показывает наклон, а след позади показывает,
 * откуда она пришла и как замедлилась у дна.
 *
 * График живёт в неподвижной системе координат `viewBox`, а не в пикселях
 * контейнера. Так он рисуется на сервере вместе с остальной страницей и
 * подстраивается под ширину колонки силами SVG — без замера контейнера,
 * `ResizeObserver` и перерисовки после гидратации.
 */

export function GradientDescent({
  locale,
  options,
}: {
  locale: Locale;
  options: Record<string, unknown>;
}) {
  const t = LABELS[locale];
  const ids = useId();

  const [lossId, setLossId] = useState(() => readLossId(options.loss));
  const [origin, setOrigin] = useState(() => readNumber(options.b0, DEFAULT_B0, X_MIN, X_MAX));
  const [rate, setRate] = useState(() => readNumber(options.eta, DEFAULT_ETA, ETA_MIN, ETA_MAX));
  const [descent, setDescent] = useState(() => begin(origin));
  const [running, setRunning] = useState(false);

  const loss = BY_ID.get(lossId) ?? NONCONVEX;

  // Ход спуска считается в ref, а не в состоянии: кадр анимации должен
  // отталкиваться от результата предыдущего шага, а не от того, что React
  // успел закоммитить к этому моменту.
  const simulation = useRef(descent);

  const move = () => {
    simulation.current = advance(simulation.current, loss, rate);
    setDescent(simulation.current);
  };

  const restart = (b: number) => {
    setRunning(false);
    simulation.current = begin(b);
    setDescent(simulation.current);
  };

  // Скорость обучения в зависимостях эффекта: сдвинув ползунок на ходу,
  // читатель отменяет текущий цикл и заводит новый. Точка при этом не
  // прыгает — её положение живёт в ref и переживает пересборку цикла.
  useEffect(() => {
    if (!running) return undefined;

    let frame = requestAnimationFrame(function tick() {
      simulation.current = advance(simulation.current, loss, rate);
      setDescent(simulation.current);

      if (simulation.current.outcome !== null) {
        setRunning(false);
        return;
      }
      frame = requestAnimationFrame(tick);
    });

    return () => cancelAnimationFrame(frame);
  }, [running, rate, loss]);

  const gradient = loss.df(descent.b);
  const value = loss.f(descent.b);
  return (
    <figure className="gdw">
      <DescentPlot loss={loss} descent={descent} gradient={gradient} value={value} label={t.figure} minimum={t.minimum} />

      <div className="gdw-controls">
        <p className="gdw-field">
          <label htmlFor={`${ids}-loss`}>{t.loss}</label>
          <select
            id={`${ids}-loss`}
            value={lossId}
            disabled={running}
            onChange={(event) => {
              setLossId(event.target.value);
              restart(origin);
            }}
          >
            <option value={NONCONVEX.id}>{NONCONVEX[locale]}</option>
            {GROUPS.map((group) => (
              <optgroup key={group.en} label={group[locale]}>
                {group.losses.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item[locale]}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </p>

        <p className="gdw-field">
          <label htmlFor={`${ids}-origin`}>
            {t.origin}: <strong>{origin.toFixed(1)}</strong>
          </label>
          <input
            id={`${ids}-origin`}
            type="range"
            min={X_MIN}
            max={X_MAX}
            step={0.1}
            value={origin}
            disabled={running}
            onChange={(event) => {
              const value = Number(event.target.value);
              setOrigin(value);
              restart(value);
            }}
          />
        </p>

        <p className="gdw-field">
          <label htmlFor={`${ids}-rate`}>
            {t.rate}: <strong>{rate.toFixed(3)}</strong>
          </label>
          <input
            id={`${ids}-rate`}
            type="range"
            min={ETA_MIN}
            max={ETA_MAX}
            step={ETA_MIN}
            value={rate}
            onChange={(event) => setRate(Number(event.target.value))}
          />
        </p>

        <div className="gdw-buttons">
          <button
            type="button"
            className="gdw-run"
            // Кнопка «пуск» после остановки начинает заново: продолжать спуск,
            // который уже сошёлся или улетел, нечего.
            onClick={() => {
              if (running) {
                setRunning(false);
                return;
              }
              if (descent.outcome !== null) restart(origin);
              setRunning(true);
            }}
          >
            {running ? t.stop : t.start}
          </button>
          <button
            type="button"
            className="gdw-secondary"
            disabled={running || descent.outcome !== null}
            onClick={move}
          >
            {t.step}
          </button>
          <button
            type="button"
            className="gdw-secondary"
            disabled={descent.iteration === 0 && !running}
            onClick={() => restart(origin)}
          >
            {t.reset}
          </button>
        </div>
      </div>

      <figcaption className="gdw-info">
        <span>
          {t.iteration}: <strong>{descent.iteration}</strong>
        </span>
        <span>
          {t.position} = <strong>{descent.b.toFixed(3)}</strong>
        </span>
        <span>
          {t.value} = <strong>{value.toFixed(3)}</strong>
        </span>
        <span>
          {t.gradient} = <strong>{gradient.toFixed(4)}</strong>
        </span>
      </figcaption>

      {descent.outcome === null ? null : (
        <p className="gdw-outcome" data-outcome={descent.outcome} role="status">
          {t[descent.outcome]}
        </p>
      )}
    </figure>
  );
}
