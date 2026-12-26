"use client";

import Link from "next/link";

import type { Block, CiteBlock, TextBlock } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

import { ChartBlockView } from "./ChartBlockView";
import { CodeBlockView } from "./CodeBlockView";
import { PlainMath } from "./InlineMarkdown";
import { MathBlockView } from "./MathBlockView";
import { QuoteBlockView } from "./QuoteBlockView";
import { RichText } from "./RichText";
import { TableBlockView } from "./TableBlockView";
import { ToolRow } from "./ToolTrace";

/**
 * Реплика диалога. Пузырь пользователя прижат вправо и залит цветом текста.
 *
 * Вопрос читателя выводится почти как есть: разметку в нём никто не
 * расставлял, а звёздочки и подчёркивания в живом тексте встречаются —
 * разбираются только формулы. Ответ Leo проходит через `RichText`: контракт
 * разрешает в нём акценты, списки и инлайн-код.
 *
 * Ширину пузыря здесь не ограничивают. Доля от ширины (`max-width: 88%`)
 * стояла и на нём, и на ходе выше, а ход прижат к краю и потому меряется по
 * содержимому. Доля внутри такого блока считается от ширины, которую как раз и
 * ищут: браузер разрывает круг по нулю, и пузырь садился на ширину самого
 * длинного слова. «Как дела?» выходило двумя строками — «как» и «дела?».
 * Предел один и живёт снаружи, на ходе.
 */
function TextBlockView({ block }: { block: TextBlock }) {
  const isUser = block.role === "user";
  return (
    <div className={isUser ? "flex justify-end" : "flex justify-start"}>
      <div
        className={
          isUser
            ? "min-w-0 rounded-[16px_16px_5px_16px] bg-[var(--color-text)] px-[15px] py-3 text-[15px] leading-[1.55] break-words whitespace-pre-wrap text-[var(--color-bg)]"
            : "flex min-w-0 flex-col gap-2 rounded-[16px_16px_16px_5px] bg-[var(--color-surface)] px-[15px] py-3 text-[15px] leading-[1.55] break-words"
        }
      >
        {isUser ? <PlainMath text={block.text} /> : <RichText text={block.text} />}
      </div>
    </div>
  );
}

/** Карточка источника. По контракту примыкает к предыдущему тексту. */
function CiteBlockView({ block, locale }: { block: CiteBlock; locale: Locale }) {
  return (
    <Link
      href={localizedPath(`/blog/${block.slug}`, locale)}
      className="flex items-center gap-2.5 rounded-[14px] bg-[var(--color-surface)] px-[13px] py-2.5 transition-transform hover:-translate-y-0.5"
    >
      <span aria-hidden className="text-[14px] opacity-60">
        ↗
      </span>
      <span className="min-w-0">
        <span className="block truncate text-[14px] font-semibold">{block.title}</span>
        {block.meta ? <span className="block text-[12px] opacity-64">{block.meta}</span> : null}
      </span>
    </Link>
  );
}

/**
 * Отрисовка одного блока.
 *
 * Виджет не знает, что делал агент: он просто разбирает `type`. Новый тип
 * блока добавляется здесь и только здесь.
 */
export function BlockRenderer({ block, locale }: { block: Block; locale: Locale }) {
  const t = getDictionary(locale);

  switch (block.type) {
    case "text":
      return <TextBlockView block={block} />;
    case "tool":
      // Одиночный след: группу соседних шагов сворачивает `ToolTrace`
      // на уровне хода, где видно соседей.
      return <ToolRow block={block} locale={locale} />;
    case "code":
      return (
        <CodeBlockView
          block={block}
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
            elapsed: (seconds) =>
              locale === "en" ? `[done in ${seconds} s]` : `[выполнено за ${seconds} с]`,
          }}
          renderArtifact={(artifact, key) => (
            <BlockRenderer key={key} block={artifact} locale={locale} />
          )}
        />
      );
    case "table":
      return <TableBlockView block={block} />;
    case "math":
      return <MathBlockView block={block} />;
    case "chart":
      return <ChartBlockView block={block} label={getDictionary(locale).leoChart} />;
    case "quote":
      return <QuoteBlockView block={block} locale={locale} />;
    case "cite":
      return <CiteBlockView block={block} locale={locale} />;
    default:
      // Неизвестный тип пропускаем: старый клиент не должен падать на
      // блоке, появившемся в новой версии бэкенда.
      return null;
  }
}
