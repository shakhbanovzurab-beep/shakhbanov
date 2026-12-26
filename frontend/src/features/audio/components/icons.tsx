/**
 * Значки проигрывателя.
 *
 * Контурные, толщина штриха 1.7 — та же, что у кнопок блоков кода и панели
 * Leo. Набор свой, а не из библиотеки: восемь фигур не стоят зависимости,
 * которая приедет в бандл целиком.
 */

const BASE = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.7,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const;

type IconProps = { readonly className?: string };

export function PlayIcon({ className }: IconProps) {
  // Заливка, а не контур: треугольник в 20 пикселей контуром читается хуже.
  return (
    <svg {...BASE} className={className} fill="currentColor" stroke="none">
      <path d="M8 5.6a1 1 0 0 1 1.5-.87l9 6.4a1 1 0 0 1 0 1.74l-9 6.4A1 1 0 0 1 8 18.4z" />
    </svg>
  );
}

export function PauseIcon({ className }: IconProps) {
  return (
    <svg {...BASE} className={className} fill="currentColor" stroke="none">
      <rect x="7" y="5" width="3.6" height="14" rx="1.4" />
      <rect x="13.4" y="5" width="3.6" height="14" rx="1.4" />
    </svg>
  );
}

/**
 * Шеврон перемотки.
 *
 * Простая двойная галочка вместо круговой стрелки с числом внутри. Круговая
 * стрелка в двадцать два пикселя читается плохо: дуга, стрелка и цифры делят
 * между собой слишком мало места, и вся фигура превращается в пятно. Число
 * стоит рядом настоящим текстом — тем же шрифтом, что и остальной интерфейс,
 * и потому чётким на любом экране.
 */
export function ChevronIcon({ back, className }: IconProps & { back?: boolean }) {
  return (
    <svg {...BASE} className={className} strokeWidth={2}>
      {back ? (
        <>
          <polyline points="13 6.5 7.5 12 13 17.5" />
          <polyline points="18.5 6.5 13 12 18.5 17.5" />
        </>
      ) : (
        <>
          <polyline points="5.5 6.5 11 12 5.5 17.5" />
          <polyline points="11 6.5 16.5 12 11 17.5" />
        </>
      )}
    </svg>
  );
}

export function VolumeIcon({ muted, className }: IconProps & { muted: boolean }) {
  return (
    <svg {...BASE} className={className}>
      <path d="M4 9.4h3.2L11.4 6v12L7.2 14.6H4z" />
      {muted ? (
        <>
          <line x1="16" y1="9.5" x2="20.5" y2="14.5" />
          <line x1="20.5" y1="9.5" x2="16" y2="14.5" />
        </>
      ) : (
        <>
          <path d="M15 9.6a3.4 3.4 0 0 1 0 4.8" />
          <path d="M17.8 7.2a7 7 0 0 1 0 9.6" />
        </>
      )}
    </svg>
  );
}

/** Слежение за текстом: строки со стрелкой, ведущей к ним. */
export function FollowIcon({ className }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <line x1="9" y1="6.5" x2="20" y2="6.5" />
      <line x1="9" y1="12" x2="20" y2="12" />
      <line x1="9" y1="17.5" x2="16" y2="17.5" />
      <polyline points="3.4 9.6 6 12 3.4 14.4" />
    </svg>
  );
}

export function CloseIcon({ className }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <line x1="6.5" y1="6.5" x2="17.5" y2="17.5" />
      <line x1="17.5" y1="6.5" x2="6.5" y2="17.5" />
    </svg>
  );
}

export function HeadphonesIcon({ className }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <path d="M4.5 14v-2a7.5 7.5 0 0 1 15 0v2" />
      <path d="M4.5 13.4h1.8a1.4 1.4 0 0 1 1.4 1.4v2.8a1.4 1.4 0 0 1-1.4 1.4H5.9A1.4 1.4 0 0 1 4.5 17.6z" />
      <path d="M19.5 13.4h-1.8a1.4 1.4 0 0 0-1.4 1.4v2.8a1.4 1.4 0 0 0 1.4 1.4h.4a1.4 1.4 0 0 0 1.4-1.4z" />
    </svg>
  );
}

export function SpinnerIcon({ className }: IconProps) {
  return (
    <svg {...BASE} className={className}>
      <path d="M12 4.2a7.8 7.8 0 1 1-7.5 5.6" />
    </svg>
  );
}
