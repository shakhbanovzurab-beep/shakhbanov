import type { ChartBlock } from "@/features/leo/types";

const HEIGHT = 110;

/**
 * Диаграмма из данных, а не картинка.
 *
 * Бэкенд отдаёт значения, фронтенд рисует их переменными палитры — поэтому
 * график перекрашивается вместе с темой и не ломается в тёмной.
 */
export function ChartBlockView({ block, label }: { block: ChartBlock; label: string }) {
  if (block.series.length === 0) return null;
  const max = Math.max(...block.series.map((point) => point.value), 1);

  return (
    <figure className="rounded-[16px] border border-[var(--color-divider)] p-4">
      {block.title ? (
        <figcaption className="mb-3.5 text-[12px] tracking-[0.1em] uppercase opacity-64">
          {block.title}
        </figcaption>
      ) : null}

      {block.kind === "bar" ? (
        <div className="flex items-end gap-2" style={{ height: HEIGHT }}>
          {block.series.map((point) => (
            <div
              key={point.label}
              className="flex h-full flex-1 flex-col items-center justify-end gap-1.5"
            >
              <div
                className="w-full rounded-[8px_8px_4px_4px] transition-[height] duration-500 ease-[cubic-bezier(.2,.7,.3,1)]"
                style={{
                  height: `${(point.value / max) * 100}%`,
                  background:
                    point.label === block.highlight
                      ? "var(--color-accent)"
                      : "var(--color-accent-2-400)",
                }}
                title={`${point.label}: ${point.value}`}
              />
              <span className="text-[10px] opacity-60">{point.label}</span>
            </div>
          ))}
        </div>
      ) : (
        <LineOrArea block={block} max={max} label={label} />
      )}
    </figure>
  );
}

/** Линия и заливка рисуются одним путём — отличается только заполнение. */
function LineOrArea({ block, max, label }: { block: ChartBlock; max: number; label: string }) {
  const width = 100;
  const step = block.series.length > 1 ? width / (block.series.length - 1) : width;
  const points = block.series.map((point, index) => ({
    x: index * step,
    y: HEIGHT - (point.value / max) * HEIGHT,
  }));

  const line = points
    .map((point, index) => `${index === 0 ? "M" : "L"}${point.x} ${point.y}`)
    .join(" ");
  const area = `${line} L${width} ${HEIGHT} L0 ${HEIGHT} Z`;

  return (
    <svg
      viewBox={`0 0 ${width} ${HEIGHT}`}
      preserveAspectRatio="none"
      className="h-[110px] w-full"
      role="img"
      aria-label={block.title ?? label}
    >
      {block.kind === "area" ? (
        <path d={area} fill="var(--color-accent-200)" />
      ) : null}
      <path
        d={line}
        fill="none"
        stroke="var(--color-accent)"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
