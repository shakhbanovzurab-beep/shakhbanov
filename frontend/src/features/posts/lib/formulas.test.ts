import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { withRenderedMath } from "./math";

/**
 * Формулы настоящих статей: разбираются ли они и доезжают ли пояснения.
 *
 * Тест написан по следу двух настоящих поломок, и обе прошли мимо сборки.
 * Первая: в `\htmlData{note=…}` попала запятая, KaTeX разобрал содержимое как
 * список пар «ключ=значение», не нашёл там списка и молча выбросил атрибут —
 * подсказка исчезла, формула осталась. Вторая: у строчной формулы потерялся
 * закрывающий доллар, и `\htmlClass{f-dist}{\rho}` напечатался читателю
 * буквально. Ни то ни другое не роняет ни разбор Markdown, ни сборку.
 *
 * Отсюда две проверки: каждая формула обязана дойти до KaTeX без ошибки, и ни
 * одна команда разметки не вправе остаться в тексте за пределами формулы.
 */

const POSTS = join(process.cwd(), "..", "content", "posts");

/**
 * Тело файла без заголовка и без кода.
 *
 * Код вырезается не для удобства: в статьях о развёртывании полно оболочечных
 * строк вида `$(. /etc/os-release)`, и наивный поиск долларов принял бы их за
 * формулы. Разбор Markdown их формулами не считает, и тест не должен.
 */
function bodyOf(raw: string): string {
  const parts = raw.split("\n---\n");
  const body = parts.length > 1 ? parts.slice(1).join("\n---\n") : raw;
  return body
    .replace(/^```[\s\S]*?^```/gm, "\n")
    .replace(/`[^`\n]*`/g, " ")
    .replace(/^::: widget[\s\S]*?^:::/gm, "\n");
}

/** Выносные и строчные формулы отдельно: KaTeX разбирает их в разных режимах. */
function formulasOf(body: string): { tex: string; kind: "block" | "inline" }[] {
  const found: { tex: string; kind: "block" | "inline" }[] = [];
  let rest = body;
  for (const match of body.matchAll(/\$\$([\s\S]+?)\$\$/g)) {
    found.push({ tex: match[1], kind: "block" });
    rest = rest.replace(match[0], " ");
  }
  for (const match of rest.matchAll(/\$([^$\n]+?)\$/g)) {
    found.push({ tex: match[1], kind: "inline" });
  }
  return found;
}

const files = readdirSync(POSTS).filter((name) => name.endsWith(".md"));

describe("формулы материалов", () => {
  it("находит материалы", () => {
    expect(files.length).toBeGreaterThan(5);
  });

  for (const name of files) {
    const body = bodyOf(readFileSync(join(POSTS, name), "utf8"));
    const formulas = formulasOf(body);
    if (formulas.length === 0) continue;

    it(`разбирает формулы ${name}`, () => {
      for (const { tex, kind } of formulas) {
        const tag = kind === "block" ? "div" : "span";
        const html = withRenderedMath(`<${tag} class="math ${kind}">${tex}</${tag}>`);
        expect(html, tex.slice(0, 70)).not.toContain("katex-error");
      }
    });

    it(`доносит пояснения до разметки в ${name}`, () => {
      const notes = [...body.matchAll(/\\htmlData\{note=([^}]*)\}/g)].map((match) => match[1]);
      if (notes.length === 0) return;

      const all = formulas
        .map(({ tex, kind }) =>
          withRenderedMath(
            `<${kind === "block" ? "div" : "span"} class="math ${kind}">${tex}</${
              kind === "block" ? "div" : "span"
            }>`,
          ),
        )
        .join("");
      for (const note of notes) {
        expect(all, note).toContain(`data-note="${note}"`);
      }
    });

    it(`не оставляет команд разметки вне формул в ${name}`, () => {
      // Всё, что между долларами, из текста вырезано: то, что осталось,
      // читатель увидит буквально.
      let outside = body;
      for (const match of body.matchAll(/\$\$[\s\S]+?\$\$|\$[^$\n]+?\$/g)) {
        outside = outside.replace(match[0], " ");
      }
      expect(outside.match(/\\html(?:Data|Class)/g) ?? []).toEqual([]);
    });
  }
});
