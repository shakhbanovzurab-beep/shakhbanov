import "server-only";

import { createHmac, timingSafeEqual } from "node:crypto";

import { cookies } from "next/headers";

/**
 * Пароль витрины инструментов `/lab`.
 *
 * Витрина — рабочая страница автора, а не материал: на ней все блоки
 * лаборатории подряд с их кодовыми именами (`docs/guides/tools.md`). Поэтому вход по
 * паролю, а не по учётной записи — заводить роль ради одной страницы незачем.
 *
 * Пароль живёт в окружении (`LAB_PASSWORD`), а не в коде: строка в
 * репозитории видна каждому, у кого есть его копия. Пустая переменная
 * закрывает страницу целиком — открытая по забывчивости витрина хуже
 * закрытой.
 *
 * В куке лежит не пароль, а подпись от него: пароль не уезжает в браузер, а
 * смена пароля сама гасит все выданные входы.
 */

export const LAB_GATE_COOKIE = "lab_gate";

/** Месяц: страницей пользуется один человек, и вводить пароль каждый день — лишнее. */
export const LAB_GATE_MAX_AGE = 60 * 60 * 24 * 30;

function configuredPassword(): string {
  return process.env.LAB_PASSWORD ?? "";
}

function sign(password: string): string {
  return createHmac("sha256", password).update("shakhbanov.org/lab").digest("hex");
}

/** Сравнение за постоянное время: по длительности ответа подпись не подобрать. */
function same(left: string, right: string): boolean {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

/** Подпись для куки, если пароль верен; иначе `null`. */
export function tokenFor(candidate: string): string | null {
  const password = configuredPassword();
  if (password === "" || !same(candidate, password)) return null;
  return sign(password);
}

/** Открыта ли витрина для этого запроса. */
export async function isUnlocked(): Promise<boolean> {
  const password = configuredPassword();
  if (password === "") return false;
  const token = (await cookies()).get(LAB_GATE_COOKIE)?.value ?? "";
  return same(token, sign(password));
}
