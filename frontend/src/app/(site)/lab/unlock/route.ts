import { cookies } from "next/headers";

import { LAB_GATE_COOKIE, LAB_GATE_MAX_AGE, tokenFor } from "@/features/lab/lib/gate";

/**
 * Вход на витрину `/lab`: форма шлёт пароль сюда, ответ — 303 обратно.
 *
 * Обычная отправка формы, а не запрос из скрипта: вход работает и до того,
 * как догрузился JavaScript, и не требует ничего от политики содержимого.
 *
 * Неверный пароль отвечает с задержкой в секунду. Перебор с ней становится
 * бессмысленным, а человеку, ошибившемуся раз, секунда незаметна.
 */

const WRONG_PASSWORD_DELAY_MS = 1000;

function back(location: string): Response {
  // Адрес относительный намеренно: за Caddy запрос приходит на внутренний
  // хост контейнера, и абсолютный адрес увёл бы браузер туда.
  return new Response(null, { status: 303, headers: { location } });
}

export async function POST(request: Request): Promise<Response> {
  const form = await request.formData();
  const password = form.get("password");
  const token = typeof password === "string" ? tokenFor(password) : null;

  if (token === null) {
    await new Promise((resolve) => setTimeout(resolve, WRONG_PASSWORD_DELAY_MS));
    return back("/lab?error=1");
  }

  (await cookies()).set(LAB_GATE_COOKIE, token, {
    path: "/lab",
    maxAge: LAB_GATE_MAX_AGE,
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
  });
  return back("/lab");
}
