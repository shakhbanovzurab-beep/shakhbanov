/** Порождение выборки с баллами для досок о метриках: воспроизводимо, с заданной долей положительных и разделимостью. */

import type { Scored } from "./metrics";

/** Генератор псевдослучайных чисел mulberry32: один и тот же seed — одна выборка. */
function rng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Нормальное число методом Бокса — Мюллера. */
function gauss(next: () => number): number {
  const u = Math.max(next(), Number.EPSILON);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * next());
}

/** Логистическая функция: переводит балл на шкале решений в вероятность. */
function sigmoid(x: number): number {
  return 1 / (1 + Math.exp(-x));
}

export type SampleOptions = {
  /** Сколько объектов в выборке. */
  readonly size: number;
  /** Доля положительного класса, от 0 до 1. */
  readonly prevalence: number;
  /** Насколько раздвинуты распределения баллов: 0 — полностью слиты. */
  readonly separation: number;
  /** Зерно генератора: одно и то же зерно даёт одну и ту же выборку. */
  readonly seed: number;
};

/**
 * Выборка с известным устройством: два гауссовых облака баллов.
 *
 * Отрицательные объекты берут баллы из распределения со средним `-separation/2`,
 * положительные — со средним `+separation/2`, оба проходят через логистическую
 * функцию. Так у читателя есть ровно две ручки — «сколько положительных» и
 * «насколько модель их различает», — и обе меняют ровно то, что обещают.
 * Размер положительного класса задаётся точно, а не в среднем: при доле 1 %
 * случайный жребий давал бы от 4 до 16 объектов на двух соседних значениях
 * ползунка, и читатель принял бы дрожание метрики за её свойство.
 */
export function sample({ size, prevalence, separation, seed }: SampleOptions): Scored[] {
  const next = rng(seed);
  const positives = Math.round(size * prevalence);
  const data: Scored[] = [];
  for (let i = 0; i < size; i += 1) {
    const label: 0 | 1 = i < positives ? 1 : 0;
    const centre = label === 1 ? separation / 2 : -separation / 2;
    data.push({ score: sigmoid(centre + gauss(next)), label });
  }
  return data;
}
