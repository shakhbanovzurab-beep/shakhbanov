import { revalidatePath, revalidateTag } from "next/cache";
import type { NextRequest } from "next/server";

/**
 * Сброс кэша по сигналу бэкенда.
 *
 * Списки материалов кэшируются на минуту, страницы статей — на пять, и без
 * этого вызова свежая статья появлялась бы в ленте с опозданием, а правка
 * заголовка доезжала бы до карточек ещё позже. Бэкенд дёргает ручку сразу
 * после записи и перечисляет, что именно устарело.
 *
 * Снаружи адрес недостижим: весь `/api/*` на домене уходит в FastAPI, сюда
 * приходит только внутренний вызов из контейнера. Токен всё равно
 * проверяется — внутренняя сеть не аутентификация.
 */
const TOKEN_HEADER = "x-revalidate-token";

// Год: сброшенные данные разрешено отдавать устаревшими, пока в фоне идёт
// пересборка. Читателю важнее мгновенный ответ, чем минута свежести, а до
// первого запроса пересборка всё равно не начнётся.
const STALE_PROFILE = "max";

type Payload = { tags?: unknown; paths?: unknown };

/** Оставляет из тела только строки: список приходит из сети. */
function strings(value: unknown, limit: number): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string").slice(0, limit);
}

export async function POST(request: NextRequest): Promise<Response> {
  const expected = process.env.REVALIDATE_TOKEN;
  if (!expected || request.headers.get(TOKEN_HEADER) !== expected) {
    return Response.json({ error: "forbidden" }, { status: 403 });
  }

  const payload = (await request.json().catch(() => ({}))) as Payload;
  const tags = strings(payload.tags, 32);
  const paths = strings(payload.paths, 64);

  for (const tag of tags) revalidateTag(tag, STALE_PROFILE);
  for (const path of paths) revalidatePath(path);

  return Response.json({ revalidated: { tags: tags.length, paths: paths.length } });
}
