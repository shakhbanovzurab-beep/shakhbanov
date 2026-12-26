/** Параметры виджета «градиентный спуск» из директивы статьи: что пришло, то и проверено, иначе — значение по умолчанию. */

import { BY_ID, NONCONVEX } from "../../lib/gradient-descent-losses";

// --- Параметры из директивы ----------------------------------------------
export const DEFAULT_B0 = 6.6;
export const DEFAULT_ETA = 0.05;
export const ETA_MIN = 0.001;
export const ETA_MAX = 1;

export function readNumber(raw: unknown, fallback: number, min: number, max: number): number {
  return typeof raw === "number" && Number.isFinite(raw)
    ? Math.min(Math.max(raw, min), max)
    : fallback;
}

export function readLossId(raw: unknown): string {
  return typeof raw === "string" && BY_ID.has(raw) ? raw : NONCONVEX.id;
}
