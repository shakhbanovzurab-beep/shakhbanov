import { readFileSync, readdirSync } from "node:fs";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

/**
 * Граница «сервер — клиент» проверяется здесь, потому что больше её не
 * проверяет ничто.
 *
 * Серверный компонент вправе **отрисовать** клиентский, но не вправе
 * **вызвать** функцию из клиентского модуля: наружу из него уходит не сама
 * функция, а ссылка на неё, и обращение к ней на сервере падает в рантайме.
 *
 * Это уже случилось: страница кабинета разбирала `?tab=` функцией `isTab` из
 * модуля с `"use client"`. Сборка прошла — маршрут динамический и на сборке не
 * отрисовывается; TypeScript границы не видит вовсе; линтер молчал. Ошибка
 * ждала первого вошедшего читателя и встретила его пятисоткой.
 *
 * Правило простое и проверяемое: из клиентского модуля серверному коду можно
 * брать компоненты (имя с заглавной) и типы. Всё остальное — камелкейсные
 * функции и значения — означает, что модуль поделили не по той границе.
 *
 * Обход каталога свой, без библиотеки поиска файлов: правило про границу
 * модулей не должно зависеть от пакета, которого нет в зависимостях проекта.
 */

// URL каталога оканчивается разделителем: путь режется ровно по его длине.
const SOURCE = fileURLToPath(new URL("../..", import.meta.url));
const APP = join(SOURCE, "app");

/** Директива всегда стоит в первых строках файла, до импортов. */
const CLIENT_DIRECTIVE = /^\s*(["'])use client\1/;

/** `import { a, type B, C } from "@/x"` — имена и путь. */
const NAMED_IMPORT = /import\s*\{([^}]*)\}\s*from\s*["'](@\/[^"']+)["']/g;

/** Все файлы модулей под каталогом, кроме тестов. */
function sourcesUnder(directory: string): string[] {
  const found: string[] = [];
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      found.push(...sourcesUnder(path));
    } else if (/\.tsx?$/.test(entry.name) && !entry.name.includes(".test.")) {
      found.push(path);
    }
  }
  return found;
}

function isClientModule(file: string): boolean {
  return CLIENT_DIRECTIVE.test(readFileSync(file, "utf8").slice(0, 200));
}

/** Куда на диске ведёт псевдоним `@/...`; null, если файла нет. */
function resolveAlias(specifier: string): string | null {
  const base = join(SOURCE, specifier.slice(2));
  for (const candidate of [`${base}.ts`, `${base}.tsx`, join(base, "index.ts")]) {
    if (existsSync(candidate)) return candidate;
  }
  return null;
}

/** Имена, взятые из модуля: без типов — их граница не касается. */
function valueImports(clause: string): string[] {
  return clause
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item.length > 0 && !item.startsWith("type "))
    .map((item) => item.split(/\s+as\s+/)[0].trim());
}

/** Компонент — имя с заглавной буквы; его отрисовать можно. */
function isComponentName(name: string): boolean {
  return /^[A-Z]/.test(name);
}

describe("граница сервера и клиента", () => {
  it("серверные модули берут из клиентских только компоненты и типы", () => {
    const offences: string[] = [];

    for (const file of sourcesUnder(APP)) {
      if (isClientModule(file)) continue;
      const source = readFileSync(file, "utf8");
      for (const [, clause, specifier] of source.matchAll(NAMED_IMPORT)) {
        const target = resolveAlias(specifier);
        if (target === null || !isClientModule(target)) continue;
        for (const name of valueImports(clause)) {
          if (!isComponentName(name)) {
            offences.push(
              `${file.slice(SOURCE.length)}: «${name}» из клиентского ${specifier}`,
            );
          }
        }
      }
    }

    expect(offences).toEqual([]);
  });
});
