/**
 * Геометрия плоскости и пространства для интерактивных блоков урока о векторах.
 *
 * Вынесена из компонентов целиком и намеренно: рисующих блоков в уроке шесть,
 * и все они делят одну систему координат, одну стрелку и один разбор
 * «одинаковы ли эти два вектора». Если держать это внутри компонентов, шестая
 * реализация разойдётся с первой — а расхождение в уроке о равенстве векторов
 * читатель заметит быстрее всех.
 *
 * Ни одна функция здесь не знает про React и про DOM: всё проверяется тестами
 * напрямую, включая ответы к заданиям.
 */

export type Pt = { readonly x: number; readonly y: number };
export type Vec3 = { readonly x: number; readonly y: number; readonly z: number };

/** Сторона холста в единицах viewBox. Холст квадратный. */
export const VIEW = 440;

/** Поле под подписи осей: снаружи сетки, но внутри viewBox. */
const PAD = 26;

/** Половина стороны сетки в клетках: сетка идёт от −span до +span. */
export const unit = (span: number): number => (VIEW - 2 * PAD) / (2 * span);

export const sx = (span: number, x: number): number => PAD + (x + span) * unit(span);
export const sy = (span: number, y: number): number => VIEW - PAD - (y + span) * unit(span);

/** Округление до десятых: в путях SVG больше знаков не видно, а вес растёт. */
export const r1 = (n: number): number => Math.round(n * 10) / 10;

/** Обратное преобразование: точка холста → клетка сетки, дробная. */
export function fromScreen(span: number, px: number, py: number): Pt {
  const u = unit(span);
  return { x: (px - PAD) / u - span, y: (VIEW - PAD - py) / u - span };
}

const clamp = (n: number, lo: number, hi: number): number => Math.min(Math.max(n, lo), hi);

/** Ближайший узел сетки, не выходящий за её край. */
export function snap(span: number, p: Pt): Pt {
  return { x: clamp(Math.round(p.x), -span, span), y: clamp(Math.round(p.y), -span, span) };
}

// --- Векторная арифметика -------------------------------------------------

export const sub = (b: Pt, a: Pt): Pt => ({ x: b.x - a.x, y: b.y - a.y });
export const shift = (p: Pt, v: Pt): Pt => ({ x: p.x + v.x, y: p.y + v.y });
export const same = (a: Pt, b: Pt): boolean => a.x === b.x && a.y === b.y;
export const isZero = (v: Pt): boolean => v.x === 0 && v.y === 0;
export const norm = (v: Pt): number => Math.hypot(v.x, v.y);

/** Косое произведение: ноль ровно тогда, когда векторы лежат на одной прямой. */
const cross = (a: Pt, b: Pt): number => a.x * b.y - a.y * b.x;
const dot = (a: Pt, b: Pt): number => a.x * b.x + a.y * b.y;

/** Одинаково направлены — длины при этом могут различаться. */
export function codirected(a: Pt, b: Pt): boolean {
  return !isZero(a) && !isZero(b) && cross(a, b) === 0 && dot(a, b) > 0;
}

/** Направлены навстречу друг другу. */
export function opposite(a: Pt, b: Pt): boolean {
  return !isZero(a) && !isZero(b) && cross(a, b) === 0 && dot(a, b) < 0;
}

/** Длины совпадают. Сравнение через квадраты: без корня и без погрешности. */
export const sameLength = (a: Pt, b: Pt): boolean => dot(a, a) === dot(b, b);

// --- Запись чисел ---------------------------------------------------------

/** Настоящий минус (U+2212): дефис в наборе формул выглядит короче цифр. */
const MINUS = "−";

export const num = (n: number): string => (n < 0 ? MINUS + String(-n) : String(n));

export const row = (v: Pt): string => `(${num(v.x)}, ${num(v.y)})`;
export const row3 = (v: Vec3): string => `(${num(v.x)}, ${num(v.y)}, ${num(v.z)})`;

/** Длина с одним знаком после запятой и без хвоста «.0» у целых. */
export function lengthLabel(v: Pt, decimal: "," | "." = ","): string {
  const l = norm(v);
  const rounded = Math.round(l * 10) / 10;
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1).replace(".", decimal);
}

/**
 * Русское склонение единицы измерения при числе.
 *
 * Дробное число всегда тянет за собой форму родительного падежа
 * единственного числа: «3,2 клетки», а не «3,2 клеток».
 */
export function plural(n: number, one: string, few: string, many: string): string {
  if (!Number.isInteger(n)) return few;
  const tens = Math.abs(n) % 100;
  const units = Math.abs(n) % 10;
  if (tens > 10 && tens < 20) return many;
  if (units === 1) return one;
  if (units > 1 && units < 5) return few;
  return many;
}

/** Точная ли длина: подпись «≈» ставится только там, где она честна. */
export const lengthIsExact = (v: Pt): boolean => Number.isInteger(norm(v));

// --- Стрелка --------------------------------------------------------------

/** Длина наконечника в единицах viewBox. */
const HEAD = 13;

type Shaft = { readonly x1: number; readonly y1: number; readonly x2: number; readonly y2: number };

/**
 * Древко стрелки, укороченное на наконечник.
 *
 * Если вести линию до самого конца, её торец вылезает за остриё и на светлой
 * теме читается зазубриной.
 */
export function shaft(x1: number, y1: number, x2: number, y2: number): Shaft {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const l = Math.hypot(dx, dy);
  if (l <= HEAD) return { x1: r1(x1), y1: r1(y1), x2: r1(x1), y2: r1(y1) };
  const k = (l - HEAD * 0.8) / l;
  return { x1: r1(x1), y1: r1(y1), x2: r1(x1 + dx * k), y2: r1(y1 + dy * k) };
}

/** Треугольник наконечника: три точки для `polygon`. */
export function head(x1: number, y1: number, x2: number, y2: number): string {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const l = Math.hypot(dx, dy);
  if (l < 1e-6) return "";
  const ux = dx / l;
  const uy = dy / l;
  const bx = x2 - ux * HEAD;
  const by = y2 - uy * HEAD;
  const w = HEAD * 0.42;
  return (
    `${r1(x2)},${r1(y2)} ` +
    `${r1(bx - uy * w)},${r1(by + ux * w)} ` +
    `${r1(bx + uy * w)},${r1(by - ux * w)}`
  );
}

// --- Пространство ---------------------------------------------------------

/** Наклон камеры: при нём видны все три оси и ни одна не вырождается в точку. */
const ELEVATION = (25 * Math.PI) / 180;

/**
 * Проекция точки пространства на холст.
 *
 * Камера смотрит на начало координат, вращается вокруг вертикали на `azimuth`
 * и приподнята над горизонтом. Ось `Oz` при любом повороте остаётся
 * вертикальной — иначе картинка «заваливается» и читатель теряет верх.
 */
export function project(v: Vec3, azimuth: number, scale: number): Pt {
  const sinA = Math.sin(azimuth);
  const cosA = Math.cos(azimuth);
  const sinE = Math.sin(ELEVATION);
  const cosE = Math.cos(ELEVATION);
  const right = -sinA * v.x + cosA * v.y;
  const up = -cosA * sinE * v.x - sinA * sinE * v.y + cosE * v.z;
  return { x: VIEW / 2 + right * scale, y: VIEW / 2 - up * scale };
}

export const same3 = (a: Vec3, b: Vec3): boolean => a.x === b.x && a.y === b.y && a.z === b.z;
