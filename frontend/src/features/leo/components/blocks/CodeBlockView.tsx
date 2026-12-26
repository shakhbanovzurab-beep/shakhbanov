"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { execute } from "@/features/leo/lib/run-code";
import { useCopied } from "@/features/leo/lib/use-copied";
import {
  COLLAPSE_AFTER_LINES,
  type Block,
  type CodeBlock,
  type RunResult,
} from "@/features/leo/types";

import type { CodeLabels } from "./code-labels";
import { Highlighted } from "./HighlightedCode";
import { IconButton } from "./IconButton";
import { RunOutput } from "./RunOutput";

type CodeBlockViewProps = {
  block: CodeBlock;
  labels: CodeLabels;
  /**
   * Отрисовка артефакта запуска.
   *
   * Артефакты приходят из состояния этого блока, поэтому передать их наверх
   * через children нельзя. Типы блоков остаются знанием одного BlockRenderer:
   * он и передаёт сюда свою отрисовку.
   */
  renderArtifact: (block: Block, key: string) => ReactNode;
  /**
   * С какой длины блок приезжает свёрнутым. По умолчанию — порог контракта
   * чата: короткий ответ Leo читают целиком, длинный сворачивают.
   *
   * Числом, а не признаком «свернуть»: в статье блоков два десятка, и там
   * свёрнуты все (`0`), а в чате — только длинные. Это одно и то же правило
   * с разным порогом, и разводить его на два режима незачем.
   */
  collapseAfter?: number;
};

/**
 * Блок кода с заголовком, нумерацией строк и запуском в песочнице.
 *
 * Состояние сворачивания держит фронтенд и в API не отправляет — так задано
 * контрактом. Номера строк живут отдельной колонкой, поэтому не попадают в
 * буфер при копировании выделения.
 */
export function CodeBlockView({
  block,
  labels,
  renderArtifact,
  collapseAfter = COLLAPSE_AFTER_LINES,
}: CodeBlockViewProps) {
  // Хвостовой перевод строки есть у любой ограды Markdown, и нумеровать
  // пустоту за концом кода незачем.
  const lines = block.code.replace(/\n+$/, "").split("\n");
  const [isCollapsed, setCollapsed] = useState(lines.length > collapseAfter);
  const [result, setResult] = useState<RunResult | null>(null);
  const [isRunning, setRunning] = useState(false);
  const { copied: isCopied, copy } = useCopied();
  // Контроллер живёт в ref: он нужен обработчику «Остановить», но перерисовки
  // от него не зависят.
  const running = useRef<AbortController | null>(null);

  // Уход со страницы во время запуска обрывает запрос: иначе ответ пришёл бы
  // в размонтированный компонент.
  useEffect(() => () => running.current?.abort(), []);

  const stop = useCallback(() => running.current?.abort(), []);

  const run = useCallback(async () => {
    const controller = new AbortController();
    running.current = controller;
    setCollapsed(false);
    setRunning(true);
    setResult(null);
    try {
      setResult(await execute(block.lang, block.code, controller.signal, labels));
    } finally {
      running.current = null;
      setRunning(false);
    }
  }, [block.code, block.lang, labels]);

  const note = [block.title, block.runtime].filter(Boolean).join(" · ");

  return (
    <figure className="overflow-hidden rounded-[16px] border border-[var(--color-divider)] bg-[var(--color-surface)]">
      <figcaption className="flex items-center gap-[9px] border-b border-[var(--color-divider)] px-3 py-[9px]">
        <span className="rounded-full bg-[var(--color-accent-200)] px-[9px] py-[3px] text-[11px] font-bold tracking-[0.08em] text-[var(--color-accent-900)] uppercase">
          {block.lang}
        </span>
        <span
          className={`flex-1 truncate text-[12px] opacity-64 ${
            isCollapsed && labels.hidden ? "text-center" : ""
          }`}
        >
          {isCollapsed && labels.hidden ? labels.hidden(lines.length) : note}
        </span>

        <IconButton
          label={isCollapsed ? labels.unfold : labels.fold}
          onClick={() => setCollapsed((value) => !value)}
        >
          {/* Свёрнутый блок — стрелки расходятся, развёрнутый — сходятся.
              Поворот на 180° тут не годится: фигура центрально-симметрична
              и от него не менялась. */}
          {isCollapsed ? (
            <>
              <polyline points="7 10 12 5 17 10" />
              <polyline points="7 14 12 19 17 14" />
            </>
          ) : (
            <>
              <polyline points="7 5 12 10 17 5" />
              <polyline points="7 19 12 14 17 19" />
            </>
          )}
        </IconButton>

        {/* Галочка вместо иконки: код уехал в буфер молча, и другого
            подтверждения у читателя нет. */}
        <IconButton
          label={isCopied ? labels.copied : labels.copy}
          onClick={() => copy(block.code)}
          done={isCopied}
        >
          {isCopied ? (
            <path d="M5 12.5l4.5 4.5L19 7.5" />
          ) : (
            <>
              <rect x="8.5" y="8.5" width="11.5" height="11.5" rx="3.4" />
              <path d="M15.5 5.2A2.6 2.6 0 0 0 13.4 4H7.4A3.4 3.4 0 0 0 4 7.4v6a2.6 2.6 0 0 0 1.2 2.1" />
            </>
          )}
        </IconButton>

        {block.runnable ? (
          <IconButton
            label={isRunning ? labels.stop : labels.run}
            onClick={isRunning ? stop : () => void run()}
            accent={isRunning}
          >
            {isRunning ? (
              <rect x="6" y="6" width="12" height="12" rx="2" />
            ) : (
              <polygon points="7 4 20 12 7 20" />
            )}
          </IconButton>
        ) : null}
      </figcaption>

      {isCollapsed ? null : (
        <div className="codeblk flex max-h-[230px] overflow-auto font-mono text-[13px] leading-[1.65]">
          <div
            aria-hidden
            className="gutter mr-3 flex-none border-r py-3.5 pl-3 text-right opacity-55 select-none"
            style={{ borderColor: "var(--code-gutter)" }}
          >
            {lines.map((line, index) => (
              <div key={`${index}-${line}`} className="pr-2.5">
                {index + 1}
              </div>
            ))}
          </div>
          <pre className="leo-code m-0 py-3.5 pr-3.5 font-[inherit] text-[inherit] leading-[inherit]">
            <code>{block.tokens ? <Highlighted tokens={block.tokens} /> : block.code}</code>
          </pre>
        </div>
      )}

      <RunOutput
        result={result}
        isRunning={isRunning}
        labels={labels}
        renderArtifact={renderArtifact}
      />
    </figure>
  );
}
