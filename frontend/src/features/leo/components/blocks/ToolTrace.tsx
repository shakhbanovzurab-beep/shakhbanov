"use client";

import { useId, useState } from "react";

import { keyed } from "@/features/leo/lib/keyed";
import { toolLabel } from "@/features/leo/lib/tool-labels";
import type { ToolBlock } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Галочка выполненного шага, крестик — сорвавшегося. */
function StepMark({ failed }: { failed: boolean }) {
  return (
    <svg
      aria-hidden
      width="13"
      height="13"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="flex-none"
      style={{ color: failed ? "var(--color-accent)" : "var(--color-accent-2-600)" }}
    >
      {failed ? <path d="M6 6l12 12M18 6L6 18" /> : <polyline points="4 12.5 9.5 18 20 6" />}
    </svg>
  );
}

/** Колечко работающего шага. */
function Spinner() {
  return (
    <span
      aria-hidden
      className="size-3 flex-none animate-[spin_0.8s_linear_infinite] rounded-full border-2 border-[var(--color-divider)] border-t-[var(--color-accent)]"
    />
  );
}

/**
 * След вызова инструмента.
 *
 * Строка с галочкой и названием шага: показывает, на чём основан ответ.
 * Название человеческое — «Поиск по блогу», а не `search_blog`; имя функции
 * остаётся только там, где перевода ещё нет.
 */
export function ToolRow({ block, locale }: { block: ToolBlock; locale: Locale }) {
  const label = toolLabel(block.tool, locale);
  return (
    <p className="flex items-center gap-2 text-[12.5px] opacity-78">
      {block.status === "running" ? <Spinner /> : <StepMark failed={block.status === "error"} />}
      {label === null ? <code className="font-mono">{block.tool}</code> : <span>{label}</span>}
      {block.note ? <span className="opacity-75">{block.note}</span> : null}
    </p>
  );
}

/**
 * Ход работы: свёрнут по умолчанию.
 *
 * Развёрнутый протокол вызовов — это шум перед ответом: читатель спросил про
 * RFM, а первым делом видит шесть строк служебных обращений и должен
 * пролистать их, чтобы добраться до сказанного. Поэтому шаги прячутся за
 * одну строку, и она же остаётся свидетельством, что ответ не выдуман: её
 * разворачивают, когда хотят проверить, откуда что взялось.
 *
 * Пока шаг выполняется, свёрнутая строка показывает именно его: читателю
 * нужно видеть, что происходит сейчас, а не что уже кончилось.
 */
export function ToolTrace({ tools, locale }: { tools: ToolBlock[]; locale: Locale }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const t = getDictionary(locale);

  const running = tools.find((tool) => tool.status === "running");
  // Сорвавшийся шаг нельзя прятать бесследно: свёрнутая строка красится в
  // цвет ошибки, иначе читатель не узнает, что часть фактов не добыта.
  const failed = tools.some((tool) => tool.status === "error");
  const summary =
    running === undefined
      ? `${t.leoTrace} · ${tools.length}`
      : (toolLabel(running.tool, locale) ?? running.tool);

  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <button
        type="button"
        onClick={() => setOpen((shown) => !shown)}
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        className="flex items-center gap-2 self-start text-[12.5px] opacity-78 transition-opacity hover:opacity-100"
      >
        {running === undefined ? (
          <svg
            aria-hidden
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className={`flex-none transition-transform ${open ? "rotate-90" : ""}`}
            style={failed ? { color: "var(--color-accent)" } : undefined}
          >
            <polyline points="9 5 16 12 9 19" />
          </svg>
        ) : (
          <Spinner />
        )}
        <span>{summary}</span>
      </button>

      {open ? (
        <div id={listId} className="flex min-w-0 flex-col gap-1.5 pl-[21px]">
          {keyed(tools, (tool) => tool.tool).map(({ key, item }) => (
            <ToolRow key={key} block={item} locale={locale} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
