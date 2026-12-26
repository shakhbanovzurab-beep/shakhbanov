"use client";

import { createContext, use, useMemo, type ReactNode } from "react";

import type { LabApi } from "./contract";
import { createHttpLabApi } from "./http";
import { createMockLabApi } from "./mock";

/**
 * Внедрение реализации API в дерево лаборатории.
 *
 * Компоненты берут API отсюда и больше нигде: подмена мока на HTTP — это одна
 * строка в месте, где провайдер поднят, а не правка каждого экрана. Тем же
 * способом тест подставляет свою реализацию, не поднимая сеть.
 */

const LabApiContext = createContext<LabApi | null>(null);

/**
 * Реализация по умолчанию.
 *
 * Пока бэкенда лаборатории нет, работает мок; переменная окружения
 * переключает на HTTP, не трогая ни один компонент. Создаётся один раз на
 * модуль: у мока есть счётчики запусков и состояние сессий.
 */
const FALLBACK: LabApi =
  process.env.NEXT_PUBLIC_LAB_API === "http" ? createHttpLabApi() : createMockLabApi();

export function LabApiProvider({ api, children }: { api?: LabApi; children: ReactNode }) {
  const value = useMemo(() => api ?? FALLBACK, [api]);

  return <LabApiContext value={value}>{children}</LabApiContext>;
}

/**
 * Доступ к API лаборатории.
 *
 * Без провайдера возвращается мок, а не ошибка: интерактивный блок живёт
 * внутри статьи и может оказаться на странице, где провайдер не поднят.
 * Уронить из-за этого весь материал было бы хуже, чем показать заглушку.
 */
export function useLabApi(): LabApi {
  return use(LabApiContext) ?? FALLBACK;
}
