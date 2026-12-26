import { FRAME_DOCUMENT, FRAME_POLICY } from "@/features/lab/lib/frame";

/**
 * Документ фрейма вывода.
 *
 * Отдельный адрес нужен ради заголовков: политика содержимого действует на
 * документ, а не на элемент, и фрейм, открытый через `srcdoc`, наследует
 * политику страницы — то есть запрет сторонних скриптов. Ни plotly, ни
 * менеджер виджетов при этом не грузятся вовсе.
 *
 * У этого документа своя политика: три источника кода и `default-src 'none'`
 * на всё остальное. Ослаблением она не является — наоборот, она строже
 * страничной во всём, кроме этих трёх адресов, а сам фрейм открывается без
 * `allow-same-origin` и до данных сайта не достаёт.
 */

export const dynamic = "force-static";

export function GET(): Response {
  return new Response(FRAME_DOCUMENT, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": FRAME_POLICY,
      // Документ один и тот же для всех: пусть лежит в кэше браузера.
      "cache-control": "public, max-age=3600, must-revalidate",
      "x-content-type-options": "nosniff",
    },
  });
}
