"use client";

import { useMemo } from "react";

import { BlockRenderer } from "@/features/leo/components/blocks/BlockRenderer";
import { keyed } from "@/features/leo/lib/keyed";
import type { Locale } from "@/shared/api/types";

import type { LabLabels } from "../lib/labels";
import { merged } from "../lib/outputs";
import { foldTerminal, needsFolding } from "../lib/terminal";
import { useWidgetChannel, type WidgetChannel } from "../hooks/useWidgetChannel";
import type { ErrorOutput, ExecutionResult, LabLanguage, LabOutput } from "../types";

import { HtmlView } from "./HtmlView";
import { InputPrompt } from "./InputPrompt";
import { ResultTable } from "./ResultTable";
import { WidgetView } from "./WidgetView";

/**
 * Вывод запуска.
 *
 * Результат — это список кусков в том порядке, в каком их выдал код: печать,
 * таблица, картинка, ошибка. Такой же порядок держит настоящий Jupyter, и
 * панель просто рисует его, ничего не переставляя и не схлопывая: читателю
 * важно, что печаталось до падения, а что после.
 */

/**
 * Ошибка исполнения.
 *
 * Имя и текст крупно, трейсбек — мельче: в учебной задаче почти всегда
 * достаточно первой строки, а стек нужен только когда её не хватило.
 */
function ErrorView({ output }: { output: ErrorOutput }) {
  return (
    <div className="lab-out border-l-2 border-[var(--color-accent)] bg-[color-mix(in_srgb,var(--color-accent)_7%,transparent)] px-4 py-3">
      <p className="font-bold text-[var(--color-accent)]">{output.ename}</p>
      <p className="mt-1 whitespace-pre-wrap">{output.evalue}</p>
      {output.traceback.length === 0 ? null : (
        <pre className="mt-2 m-0 overflow-auto opacity-60">{output.traceback.join("\n")}</pre>
      )}
    </div>
  );
}

function OutputView({
  output,
  labels,
  locale,
  widgets,
  session,
}: {
  output: LabOutput;
  labels: LabLabels;
  locale: Locale;
  widgets: WidgetChannel;
  /** Сессия ячейки: по ней уходит ответ на `input()`. */
  session?: { id: string; language: LabLanguage };
}) {
  switch (output.type) {
    case "stream":
      return (
        <pre
          className={`lab-out m-0 max-h-[26rem] overflow-auto px-4 py-3 whitespace-pre-wrap ${
            output.name === "stderr" ? "text-[var(--color-accent)]" : ""
          }`}
        >
          {needsFolding(output.text) ? foldTerminal(output.text).join("\n") : output.text}
        </pre>
      );

    case "value":
      return (
        <pre className="lab-out m-0 overflow-auto px-4 py-3">
          <span className="opacity-45">
            {output.execution_count === null ? "" : `Out[${output.execution_count}]: `}
          </span>
          {output.text}
        </pre>
      );

    case "table":
      return <ResultTable output={output} labels={labels} />;

    case "html":
      return <HtmlView output={output} />;

    case "widget":
      return (
        <WidgetView output={output} messages={widgets.messages} onSend={widgets.send} />
      );

    case "input":
      return <InputPrompt output={output} label={labels.answer} session={session} />;

    // Сообщения канала виджетов рисовать нечем: они служебные и уже учтены
    // тем виджетом, к которому относятся.
    case "comm":
      return null;

    case "error":
      return <ErrorView output={output} />;

    case "image":
      return (
        <div className="px-4 py-3">
          {/* Картинка приходит из песочницы как base64 — это не файл проекта,
              и оптимизировать её next/image нечем. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={`data:${output.mime};base64,${output.data}`}
            alt=""
            className="max-w-full rounded-[10px]"
          />
        </div>
      );

    case "block":
      return (
        <div className="px-4 py-3">
          <BlockRenderer block={output.block} locale={locale} />
        </div>
      );

    default:
      return null;
  }
}

type OutputPanelProps = {
  result: ExecutionResult | null;
  isRunning: boolean;
  labels: LabLabels;
  locale: Locale;
  /** Вывод, пришедший потоком до конца запуска. Рисуется тем же кодом. */
  live?: LabOutput[];
  /**
   * Сессия, в которой считался этот вывод.
   *
   * Нужна виджетам, и только им: без обратного адреса ползунок двигался бы
   * на картинке, а обработчик в Python не срабатывал бы никогда. Там, где
   * сессии нет, виджет остаётся неподвижным — это честнее, чем не показать
   * его вовсе.
   */
  session?: { id: string; language: LabLanguage };
};

/** Общая пустая ссылка: литерал в значении по умолчанию менялся бы каждый кадр. */
const NOTHING: LabOutput[] = [];

export function OutputPanel({
  result,
  isRunning,
  labels,
  locale,
  live = NOTHING,
  session,
}: OutputPanelProps) {
  const outputs = useMemo(
    () => merged(isRunning ? live : (result?.outputs ?? [])),
    [isRunning, live, result],
  );
  const widgets = useWidgetChannel(outputs, session);

  if (outputs.length === 0) {
    return (
      <p className="lab-out px-4 py-6 text-center opacity-55">
        {/* Остановленная ячейка называется остановленной. «Пусто» на месте
            прерванного счёта читается как «ничего не произошло», хотя
            произошло ровно то, что просили. */}
        {isRunning
          ? labels.running
          : result?.status === "cancelled"
            ? labels.status.cancelled
            : labels.emptyResult}
      </p>
    );
  }

  return (
    <div className="flex flex-col divide-y divide-[var(--color-divider)]">
      {/* Ключ — вид вывода, а не содержимое: у печати оно меняется на каждом
          кусочке потока, и блок пересоздавался бы вместе с прокруткой. Повторы
          `keyed` различает счётчиком, то есть ключ выходит позиционным и
          устойчивым. */}
      {keyed(outputs, (output) => {
        if (output.type === "stream") return `stream-${output.name}`;
        // У виджетов ключ по модели: их бывает несколько в одной ячейке, и
        // позиционный ключ переставлял бы их местами при дописывании вывода.
        if (output.type === "widget") return `widget-${output.model_id}`;
        return output.type;
      }).map(({ key, item }) => (
        <OutputView
          key={key}
          output={item}
          labels={labels}
          locale={locale}
          widgets={widgets}
          session={session}
        />
      ))}
    </div>
  );
}
