import { readFile } from "node:fs/promises";
import path from "node:path";

/**
 * Шрифт и размеры социальной карточки.
 *
 * Вынесено из модуля с компонентом: файл, экспортирующий и React-компонент, и
 * утилиты, ломает Fast Refresh и правило «в файле компонента — только
 * компоненты».
 *
 * Шрифт лежит в репозитории, а не тянется из сети: сборка не должна зависеть
 * от доступности внешнего CDN, а кириллицу шрифт по умолчанию у `next/og` не
 * отрисовывает. Путь ведёт в `public/` — standalone-образ копирует только его,
 * `.next` и `node_modules`; из `src` в рантайм не попадает ничего.
 */
export const OG_SIZE = { width: 1200, height: 630 };

let cached: ArrayBuffer | null = null;

/** Данные шрифта; файл читается один раз на процесс. */
export async function ogFont(): Promise<ArrayBuffer> {
  if (cached) return cached;
  const file = await readFile(path.join(process.cwd(), "public/og/og-font-bold.ttf"));
  cached = file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength) as ArrayBuffer;
  return cached;
}
