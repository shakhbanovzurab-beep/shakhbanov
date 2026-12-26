"use client";

import { BlockRenderer } from "@/features/leo/components/blocks/BlockRenderer";
import { CodeBlockView } from "@/features/leo/components/blocks/CodeBlockView";
import type { CodeBlock, CodeToken } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/**
 * Блок кода статьи с кнопкой запуска.
 *
 * Своей вёрстки здесь нет ни строки: рисует тот же `CodeBlockView`, что и
 * блоки кода в ответах Leo. Блок с запуском в проекте уже был, и второй,
 * написанный отдельно для статей, разошёлся бы с первым видом и поведением на
 * первой же правке — а читателю это один и тот же блок, где бы он его ни
 * встретил.
 *
 * Отсюда и всё остальное: песочница та же (`/api/v1/leo/run` ходит в ту же
 * учебную среду, что и витрина `/lab`), подписи те же, вывод рисуется тем же
 * `BlockRenderer` — картинка из matplotlib и таблица из pandas приезжают
 * готовыми блоками и показываются как в чате.
 */

/** Токены подсветки из параметров виджета. Чужой формат — лучше без подсветки. */
function readTokens(raw: unknown): CodeToken[][] | null {
  if (!Array.isArray(raw)) return null;
  const lines: CodeToken[][] = [];
  for (const line of raw) {
    if (!Array.isArray(line)) return null;
    const tokens: CodeToken[] = [];
    for (const token of line) {
      if (!Array.isArray(token) || token.length !== 2) return null;
      const [css, text] = token as unknown[];
      if (typeof css !== "string" || typeof text !== "string") return null;
      tokens.push([css, text]);
    }
    lines.push(tokens);
  }
  return lines;
}

export function RunnableCode({
  locale,
  options,
}: {
  locale: Locale;
  options: Record<string, unknown>;
}) {
  const code = typeof options.code === "string" ? options.code : "";
  // Пустой блок рисовать нечего: разбор ограды такого не даёт, но параметры
  // приезжают строкой из атрибута, и испорченная строка не повод падать.
  if (code === "") return null;

  const t = getDictionary(locale);
  const block: CodeBlock = {
    type: "code",
    lang: typeof options.lang === "string" ? options.lang : "python",
    title: null,
    runtime: null,
    code,
    runnable: true,
    tokens: readTokens(options.tokens),
  };

  return (
    <div className="art-runnable">
      <CodeBlockView
        block={block}
        // В статье блок приезжает свёрнутым: их тут два десятка, и развёрнутые
        // подряд они превращают текст в простыню кода. Раскрывает читатель —
        // или сама кнопка запуска, когда он её нажимает.
        collapseAfter={0}
        labels={{
          run: t.leoRun,
          running: t.leoRunning,
          plot: t.leoRunPlot,
          stop: t.leoStop,
          fold: t.leoFold,
          unfold: t.leoUnfold,
          copy: t.leoCopyCode,
          copied: t.codeCopied,
          failed: t.leoRunFailed,
          stopped: t.leoRunStopped,
          // Сколько строк под шапкой — единственная подсказка у свёрнутого
          // блока: иначе два десятка одинаковых плашек подряд не отличить.
          hidden: (count) => t.codeHidden.replace("{n}", String(count)),
          // Отметки времени нет: блок считается мгновенно, и «выполнено за
          // 0.00 с» под каждым из двух десятков блоков — только шум.
        }}
        renderArtifact={(artifact, key) => (
          <BlockRenderer key={key} block={artifact} locale={locale} />
        )}
      />
    </div>
  );
}
