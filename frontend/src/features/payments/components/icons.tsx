/**
 * Иконки платёжных форм: Lucide-манера, линия 1.8 на сетке 24.
 * Декоративные — `aria-hidden`: смысл всегда продублирован текстом рядом.
 */

type IconProps = { className?: string };

const BASE = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export function HeartIcon({ className = "size-5" }: IconProps) {
  return (
    <svg {...BASE} className={className} fill="currentColor" stroke="none">
      <path d="M12 20.5s-7.5-4.4-7.5-10.2A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.7c0 5.8-7.5 10.2-7.5 10.2z" />
    </svg>
  );
}

export function LockIcon({ className = "size-5" }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <rect x="5" y="10.5" width="14" height="10" rx="2.5" />
      <path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" />
    </svg>
  );
}

export function CheckIcon({ className = "size-[18px]" }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}

export function CodeIcon({ className = "size-[18px]" }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5M13.5 5l-3 14" />
    </svg>
  );
}

/** Значок файла: лист с загнутым углом, «молния» архива и подпись формата. */
export function FileBadge({ label }: { label: string }) {
  return (
    <svg viewBox="0 0 96 112" className="h-[104px] w-[90px] drop-shadow-sm" aria-hidden>
      <path d="M10 4h52l26 26v72a6 6 0 0 1-6 6H10a6 6 0 0 1-6-6V10a6 6 0 0 1 6-6z" fill="#fff" stroke="#d9d4cc" />
      <path d="M62 4v20a6 6 0 0 0 6 6h20" fill="#efebe5" stroke="#d9d4cc" />
      <rect x="40" y="4" width="10" height="46" fill="#55534f" />
      {[10, 20, 30, 40].map((y) => (
        <rect key={y} x={y % 20 === 0 ? 45 : 40} y={y} width="5" height="5" fill="#c9c4bc" />
      ))}
      <text x="48" y="92" textAnchor="middle" fontSize="18" fontWeight="600" fill="#6b6862" fontFamily="system-ui, sans-serif">
        {label}
      </text>
    </svg>
  );
}
