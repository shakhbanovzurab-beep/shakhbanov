"use client";

import { type PointerEvent, type ReactNode, useCallback, useRef } from "react";

import { fromScreen, type Pt, snap, VIEW } from "../../../lib/vectors";
import { axes, sheet } from "./stage-frames";

/**
 * Холст, сетка и стрелки: общая часть всех рисующих блоков урока.
 *
 * Холст живёт в неподвижном `viewBox`, а не в пикселях контейнера. Так он
 * приезжает готовым с сервера и подстраивается под ширину колонки силами SVG:
 * без замера контейнера, `ResizeObserver` и перерисовки после гидратации.
 *
 * Перетаскивание работает «ближайшей ручкой»: попасть пальцем в кружок
 * радиусом восемь единиц на телефоне невозможно, и требовать этого от читателя
 * значит превратить урок о векторах в тренажёр меткости.
 */

type BoardProps = {
  readonly span: number;
  /** Описание картинки для тех, кто её не видит. */
  readonly title: string;
  readonly frame: ReactNode;
  readonly children: ReactNode;
  /** Нажатие: блок сам решает, какую ручку взять — обычно ближайшую. */
  readonly onGrab?: (p: Pt) => void;
  readonly onMove?: (p: Pt) => void;
  /** Мелкий холст: у карточек монтажного листа своя рамка и свои поля. */
  readonly compact?: boolean;
};

function Board({ span, title, frame, children, onGrab, onMove, compact = false }: BoardProps) {
  const art = useRef<SVGSVGElement>(null);
  const held = useRef(false);

  const cell = useCallback(
    (event: PointerEvent<HTMLDivElement>): Pt | null => {
      // Мерить надо саму картинку: у обёртки есть поля, и её прямоугольник
      // на несколько пикселей больше области viewBox.
      const node = art.current;
      if (node === null) return null;
      const rect = node.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return null;
      const px = ((event.clientX - rect.left) / rect.width) * VIEW;
      const py = ((event.clientY - rect.top) / rect.height) * VIEW;
      return snap(span, fromScreen(span, px, py));
    },
    [span],
  );

  const down = useCallback(
    (event: PointerEvent<HTMLDivElement>) => {
      if (onGrab === undefined) return;
      const p = cell(event);
      if (p === null) return;
      held.current = true;
      event.currentTarget.setPointerCapture(event.pointerId);
      onGrab(p);
    },
    [cell, onGrab],
  );

  const move = useCallback(
    (event: PointerEvent<HTMLDivElement>) => {
      if (!held.current || onMove === undefined) return;
      const p = cell(event);
      if (p !== null) onMove(p);
    },
    [cell, onMove],
  );

  const release = useCallback(() => {
    held.current = false;
  }, []);

  const cls = [compact ? "sw-board sw-board-small" : "sw-board", onGrab === undefined ? "" : "sw-board-live"]
    .filter(Boolean)
    .join(" ");

  return (
    <div
      className={cls}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={release}
      onPointerCancel={release}
    >
      <svg ref={art} viewBox={`0 0 ${VIEW} ${VIEW}`} role="img" aria-label={title}>
        {frame}
        {children}
      </svg>
    </div>
  );
}

type SurfaceProps = Omit<BoardProps, "frame">;

/**
 * Монтажный лист: сетка без осей и без чисел.
 *
 * До того как введены координаты, оси на картинке — спойлер: читатель начинает
 * считать клетки от центра вместо того, чтобы смотреть на длину и направление.
 */
export function Sheet(props: SurfaceProps) {
  return <Board {...props} frame={sheet(props.span)} />;
}

type ChartProps = SurfaceProps & { readonly step?: number; readonly names?: readonly [string, string] };

/** Координатная плоскость: сетка, оси и числа. Появляется, когда без них уже нельзя. */
export function Chart({ step, names, ...props }: ChartProps) {
  return <Board {...props} frame={axes({ span: props.span, step, names })} />;
}
