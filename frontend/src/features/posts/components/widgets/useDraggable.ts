"use client";

import { useCallback, useRef, useState } from "react";

/**
 * Перетаскивание точки по холсту SVG.
 *
 * Координаты приходят в пикселях экрана, а точка живёт в координатах данных,
 * и между ними стоит `viewBox`: холст растягивается под ширину колонки, и
 * множитель у него свой на каждом экране. Пересчёт идёт через
 * `getBoundingClientRect` самого `<svg>` — то есть по фактическому размеру,
 * а не по числам из `viewBox`.
 *
 * Захват указателя (`setPointerCapture`) обязателен: без него быстрый рывок
 * уводит курсор за пределы холста, события перестают приходить, и точка
 * застревает на полпути.
 *
 * Клавиатура — не довесок, а вторая половина: точку двигают стрелками, и
 * этого достаточно, чтобы блок был проходим без мыши. Заодно только этим
 * путём его и можно проверить тестом — в jsdom у элементов нулевой размер, и
 * перетаскивание там не воспроизводится в принципе.
 */

export type Point = { readonly x: number; readonly y: number };

export type Extent = {
  readonly minX: number;
  readonly maxX: number;
  readonly minY: number;
  readonly maxY: number;
};

/** Отступ холста в единицах `viewBox`: поля вокруг области данных. */
export type Frame = {
  readonly size: number;
  readonly pad: number;
};

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

export function useDraggable(
  initial: Point,
  extent: Extent,
  frame: Frame,
  step: number,
): {
  readonly point: Point;
  readonly svgRef: React.RefObject<SVGSVGElement | null>;
  readonly dragging: boolean;
  /** Поставить точку куда велят: доска меняет выборку — меняются и координаты. */
  readonly reset: (next: Point) => void;
  readonly handlers: {
    readonly onPointerDown: (event: React.PointerEvent<SVGGElement>) => void;
    readonly onPointerMove: (event: React.PointerEvent<SVGGElement>) => void;
    readonly onPointerUp: (event: React.PointerEvent<SVGGElement>) => void;
    readonly onKeyDown: (event: React.KeyboardEvent<SVGGElement>) => void;
  };
} {
  const [point, setPoint] = useState(initial);
  const [dragging, setDragging] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const place = useCallback(
    (clientX: number, clientY: number) => {
      const svg = svgRef.current;
      if (svg === null) return;
      const box = svg.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) return;

      // Из пикселей экрана в единицы viewBox, оттуда — в единицы данных.
      const inner = frame.size - frame.pad * 2;
      const viewX = ((clientX - box.left) / box.width) * frame.size;
      const viewY = ((clientY - box.top) / box.height) * frame.size;
      const ratioX = (viewX - frame.pad) / inner;
      const ratioY = 1 - (viewY - frame.pad) / inner;

      setPoint({
        x: clamp(extent.minX + ratioX * (extent.maxX - extent.minX), extent.minX, extent.maxX),
        y: clamp(extent.minY + ratioY * (extent.maxY - extent.minY), extent.minY, extent.maxY),
      });
    },
    [extent, frame],
  );

  const nudge = useCallback(
    (dx: number, dy: number) => {
      setPoint((current) => ({
        x: clamp(current.x + dx, extent.minX, extent.maxX),
        y: clamp(current.y + dy, extent.minY, extent.maxY),
      }));
    },
    [extent],
  );

  return {
    point,
    svgRef,
    dragging,
    reset: setPoint,
    handlers: {
      onPointerDown: (event) => {
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        setDragging(true);
        place(event.clientX, event.clientY);
      },
      onPointerMove: (event) => {
        if (!dragging) return;
        place(event.clientX, event.clientY);
      },
      onPointerUp: (event) => {
        if (event.currentTarget.hasPointerCapture(event.pointerId)) {
          event.currentTarget.releasePointerCapture(event.pointerId);
        }
        setDragging(false);
      },
      onKeyDown: (event) => {
        const moves: Record<string, [number, number]> = {
          ArrowLeft: [-step, 0],
          ArrowRight: [step, 0],
          ArrowUp: [0, step],
          ArrowDown: [0, -step],
        };
        const move = moves[event.key];
        if (move === undefined) return;
        event.preventDefault();
        nudge(move[0], move[1]);
      },
    },
  };
}
