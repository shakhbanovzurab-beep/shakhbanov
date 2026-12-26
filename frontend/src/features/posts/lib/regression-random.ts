/** Воспроизводимая случайность досок о регрессии: генератор с зерном и выборки из него. */

import type { Row } from "./regression";

/**
 * Генератор с зерном.
 *
 * `Math.random` недопустим: разметку доски рисует сервер, а оживляет браузер,
 * и разошедшаяся выборка дала бы разную картинку до и после гидратации.
 */
export function stream(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x9e3779b9) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 16), 0x21f0aaad);
    t = Math.imul(t ^ (t >>> 15), 0x735a2d97);
    return ((t ^ (t >>> 15)) >>> 0) / 4294967296;
  };
}

/** Нормальное число из равномерного потока — преобразование Бокса — Мюллера. */
export function normal(next: () => number): number {
  const u = Math.max(next(), 1e-12);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * next());
}

/**
 * Два признака с заданной корреляцией и отклик, зависящий от обоих поровну.
 *
 * Второй признак собирается из первого и независимого шума в пропорции,
 * которая и даёт нужную корреляцию: так она задаётся числом, а не подбирается.
 */
export function correlated(
  size: number,
  corr: number,
  noise: number,
  seed: number,
): Row[] {
  const next = stream(seed);
  const rows: Row[] = [];
  const mix = Math.sqrt(Math.max(1 - corr * corr, 0));
  for (let i = 0; i < size; i += 1) {
    const a = normal(next);
    const b = corr * a + mix * normal(next);
    rows.push({ x: [a, b], y: 1 + a + b + noise * normal(next) });
  }
  return rows;
}

/** Выборка с возвращением: те же данные, другой их состав. */
export function resample(rows: readonly Row[], seed: number): Row[] {
  const next = stream(seed);
  const out: Row[] = [];
  for (let i = 0; i < rows.length; i += 1) {
    out.push(rows[Math.floor(next() * rows.length)]);
  }
  return out;
}
