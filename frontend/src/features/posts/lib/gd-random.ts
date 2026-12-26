/** Случайность досок о градиентном спуске, одинаковая на сервере и в браузере. */

import type { Sample } from "./gd";

/**
 * Перетасовка с заданным зерном.
 *
 * `Math.random` здесь недопустим: разметку доски рисует сервер, а оживляет
 * браузер, и разошедшийся порядок примеров дал бы разную картинку до и после
 * гидратации. Зерно делает опыт воспроизводимым и для теста тоже.
 */
export function shuffle(count: number, seed: number): number[] {
  let state = seed >>> 0;
  const random = (): number => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  const order = Array.from({ length: count }, (_, i) => i);
  for (let i = count - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    const swap = order[i];
    order[i] = order[j];
    order[j] = swap;
  }
  return order;
}

/**
 * Выборка «шумная прямая» с заданным зерном.
 *
 * Тоже без `Math.random`, и по той же причине. Шум нормальный, получен
 * преобразованием Бокса — Мюллера: равномерный дал бы облако с прямыми
 * краями, по которому не видно, что предел ошибки задаётся дисперсией.
 */
export function cloud(
  count: number,
  slope: number,
  intercept: number,
  spread: number,
  from: number,
  to: number,
  seed: number,
): Sample[] {
  let state = seed >>> 0;
  const random = (): number => {
    state = (state + 0x9e3779b9) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 16), 0x21f0aaad);
    t = Math.imul(t ^ (t >>> 15), 0x735a2d97);
    return ((t ^ (t >>> 15)) >>> 0) / 4294967296;
  };

  const points: Sample[] = [];
  for (let i = 0; i < count; i += 1) {
    const x = from + ((to - from) * i) / (count - 1);
    const u = Math.max(random(), 1e-12);
    const v = random();
    const noise = Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    points.push({ x, y: slope * x + intercept + spread * noise });
  }
  return points;
}
