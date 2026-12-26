"use client";

/**
 * Тело панели Leo.
 *
 * Вынесено из `LeoPanel` и грузится по требованию. Причина в размере: сюда
 * тянутся отрисовщик блоков, подсветка кода, таблицы, графики и — через
 * формулы — KaTeX. Панель примонтирована в макете сайта, то есть до этого
 * разделения всё перечисленное доезжало до браузера на каждой странице, хотя
 * открывает панель меньшинство читателей.
 */

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { dailyChips, noChips, subscribeChips } from "@/features/leo/lib/chips";
import { withFragment } from "@/features/leo/lib/draft";
import { userText } from "@/features/leo/lib/turn-text";
import { useMood } from "@/features/leo/lib/use-mood";
import { useVisualViewport } from "@/features/leo/lib/use-visual-viewport";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { Composer } from "./Composer";
import { PanelHeader } from "./DialogHeader";
import { LiveAnswer, Turn } from "./DialogTurn";
import { useLeo } from "./LeoProvider";
import { LeoQuestionPrompt } from "./LeoQuestionPrompt";

/** Размеры панели: обычная и полноэкранная — значения из прототипа. */
const PANEL_SIZE = {
  normal: { width: "min(400px,calc(100vw - 40px))", height: "min(620px,calc(100vh - 130px))" },
  full: { width: "min(1100px,calc(100vw - 48px))", height: "calc(100vh - 120px)" },
} as const;

export function LeoDialog({ locale }: { locale: Locale }) {
  const { state, question, actions } = useLeo();
  const t = getDictionary(locale);
  const [draft, setDraft] = useState("");
  const [isFull, setFull] = useState(false);
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const draftRef = useRef<HTMLTextAreaElement>(null);
  const panelRef = useRef<HTMLElement>(null);

  const mood = useMood(locale, state.isOpen);
  useVisualViewport(panelRef);

  // Набор подсказок зависит от даты и от идентификатора в localStorage —
  // на сервере нет ни того, ни другого. Поэтому он читается как внешний
  // источник: до гидратации подсказок нет, и разметке нечему разойтись.
  const chips = useSyncExternalStore(
    subscribeChips,
    useCallback(() => dailyChips(locale), [locale]),
    noChips,
  );

  useEffect(() => {
    const list = listRef.current;
    if (list) requestAnimationFrame(() => list.scrollTo({ top: list.scrollHeight }));
  }, [state.turns, state.isThinking, state.liveText, state.liveBlocks, question]);

  // Фрагмент прикрепили — читателю остаётся написать вопрос, и поле должно
  // ждать его само: панель в этот момент только что открылась из статьи, и
  // курсор стоит где-то на её тексте.
  useEffect(() => {
    if (state.attachment !== null) draftRef.current?.focus();
  }, [state.attachment]);

  const send = () => {
    const asked = draft.trim();
    if (!asked && state.attachment === null) return;
    actions.ask(state.attachment ? withFragment(state.attachment, asked, t) : asked);
    setDraft("");
    // Не resizeDraft: состояние ещё не дошло до DOM, и высота посчиталась бы по
    // старому тексту. height:auto при rows=1 сразу даёт одну строку.
    if (draftRef.current) draftRef.current.style.height = "auto";
  };

  const size = isFull ? PANEL_SIZE.full : PANEL_SIZE.normal;

  return (
        // На телефоне панель занимает весь экран, и кнопка Leo под ней не
        // видна — закрывают её крестиком в шапке или клавишей Escape.
        <section
          ref={panelRef}
          aria-label="Leo"
          onKeyDown={(event) => {
            if (event.key !== "Escape" || event.nativeEvent.isComposing) return;
            event.stopPropagation();
            actions.close();
          }}
          className="fu leo-panel flex flex-col overflow-hidden rounded-[24px] border border-[var(--color-divider)] bg-[var(--color-bg)] shadow-[var(--shadow-lg)] transition-[width,height] duration-300 ease-[cubic-bezier(.2,.7,.3,1)]"
          style={{ width: size.width, height: size.height }}
        >
          <PanelHeader
            mood={mood ?? t.leoStatus}
            isFull={isFull}
            onReset={actions.reset}
            onToggleFull={() => setFull((value) => !value)}
            onClose={actions.close}
            labels={{ add: t.leoNew, exit: t.leoExit, full: t.leoFull, close: t.leoClose }}
          />

          <div
            ref={listRef}
            className="flex min-h-0 flex-1 flex-col gap-3.5 overflow-y-auto overscroll-contain p-[18px]"
          >
            {state.turns.map((turn, index) => (
              <Turn
                key={turn.id}
                turn={turn}
                locale={locale}
                isFirst={index === 0}
                editing={editing?.id === turn.id ? editing.text : null}
                isRetrying={retryingId === turn.id && state.isThinking}
                labels={{
                  copy: t.leoCopy,
                  copied: t.codeCopied,
                  edit: t.leoEdit,
                  retry: t.leoRetry,
                  cancel: t.leoCancel,
                  send: t.leoSend,
                }}
                onDraft={(text) => setEditing({ id: turn.id, text })}
                onCancelEdit={() => setEditing(null)}
                onStartEdit={() => setEditing({ id: turn.id, text: userText(turn) })}
                onSubmitEdit={(text) => {
                  actions.editAsk(turn.id, text);
                  setEditing(null);
                }}
                onRetry={() => {
                  setRetryingId(turn.id);
                  actions.retry(turn.id);
                }}
              />
            ))}

            <LiveAnswer
              isThinking={state.isThinking}
              text={state.liveText}
              blocks={state.liveBlocks}
              statusLabel={state.statusLabel}
              locale={locale}
            />

            {/* Вопрос агента — последняя реплика разговора, пока на него не
                ответили. Отсюда его видно там же, где читатель и так смотрит. */}
            <LeoQuestionPrompt skipLabel={t.leoSkip} />
          </div>

          {state.turns.length <= 1 && chips.length > 0 ? (
            // Сетка, а не перенос по ширине: подсказок всегда четыре, и ряд
            // не должен перестраиваться под длину сегодняшних надписей. Две
            // колонки на телефоне и в обычной панели, четыре — в развёрнутой,
            // где ширины хватает на весь ряд. Ширина ограничена, чтобы чипы
            // не растягивались во весь экран.
            <div
              className={`grid grid-cols-2 gap-[7px] px-[18px] pb-2 ${
                isFull ? "max-w-[880px] sm:grid-cols-4" : "max-w-[560px]"
              }`}
            >
              {chips.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  onClick={() => actions.ask(chip.ask)}
                  title={chip.ask}
                  className="truncate rounded-full border border-[var(--color-divider)] px-2.5 py-[7px] text-center text-[13px] font-semibold whitespace-nowrap transition-[border-color,background] hover:border-transparent hover:bg-[var(--color-surface)]"
                >
                  {chip.label}
                </button>
              ))}
            </div>
          ) : null}

          <Composer
            fieldRef={draftRef}
            draft={draft}
            attachment={state.attachment}
            isBusy={state.isThinking}
            onDraft={setDraft}
            onSend={send}
            onStop={actions.stop}
            onDetach={actions.detach}
            labels={{
              placeholder: t.leoPlaceholder,
              send: t.leoSend,
              stop: t.leoStop,
              fragment: t.leoFragmentLabel,
              fragmentPlaceholder: t.leoFragmentPlaceholder,
              dropFragment: t.leoFragmentDrop,
            }}
          />
        </section>
  );
}
