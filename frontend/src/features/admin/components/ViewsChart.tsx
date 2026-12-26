import type { ChartPoint } from "@/features/admin/api/queries";

const WIDTH = 720;
const HEIGHT = 210;
const LEFT = 52;
const TOP = 12;
const TICK_COUNT = 4;

/**
 * График просмотров по дням.
 *
 * Рисуется на сервере обычным SVG: библиотека графиков ради одной кривой
 * добавила бы в бандл больше, чем весит вся страница.
 */
export function ViewsChart({ points, label }: { points: ChartPoint[]; label: string }) {
  if (points.length < 2) {
    return (
      <p className="rounded-2xl border border-dashed border-[var(--color-divider)] px-6 py-16 text-center text-[16px] opacity-70">
        Данных пока недостаточно для графика
      </p>
    );
  }

  const maxValue = Math.max(...points.map((point) => point.value), 1);
  const scaleX = (index: number) =>
    LEFT + ((WIDTH - LEFT - 8) * index) / (points.length - 1);
  const scaleY = (value: number) => TOP + (HEIGHT - TOP) * (1 - value / maxValue);

  // Кривая Безье через середины отрезков — сглаживает ломаную без библиотеки.
  const path = points
    .map((point, index) => {
      const x = scaleX(index);
      const y = scaleY(point.value);
      if (index === 0) return `M${x} ${y}`;
      const previousX = scaleX(index - 1);
      const previousY = scaleY(points[index - 1].value);
      const midX = (previousX + x) / 2;
      return `C${midX} ${previousY} ${midX} ${y} ${x} ${y}`;
    })
    .join(" ");

  const area = `${path} L${scaleX(points.length - 1)} ${HEIGHT} L${scaleX(0)} ${HEIGHT} Z`;
  const ticks = Array.from({ length: TICK_COUNT + 1 }, (_, index) => {
    const value = Math.round((maxValue / TICK_COUNT) * index);
    return { value, y: scaleY(value) };
  });

  return (
    <figure className="rounded-2xl border border-[var(--color-divider)] p-5">
      <figcaption className="mb-4 text-[12px] font-bold tracking-[0.12em] uppercase opacity-64">
        {label}
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT + 20}`}
        className="w-full"
        role="img"
        aria-label={`${label}: максимум ${maxValue}`}
      >
        <defs>
          <linearGradient id="views-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-accent)" stopOpacity="0.28" />
            <stop offset="100%" stopColor="var(--color-accent)" stopOpacity="0" />
          </linearGradient>
        </defs>

        {ticks.map((tick) => (
          <g key={tick.value}>
            <line
              x1={LEFT}
              x2={WIDTH - 8}
              y1={tick.y}
              y2={tick.y}
              stroke="var(--color-divider)"
              strokeWidth="1"
            />
            <text x={0} y={tick.y + 4} fontSize="10" fill="currentColor" opacity="0.45">
              {tick.value}
            </text>
          </g>
        ))}

        <path d={area} fill="url(#views-fill)" />
        <path d={path} fill="none" stroke="var(--color-accent)" strokeWidth="2" />
      </svg>
    </figure>
  );
}
