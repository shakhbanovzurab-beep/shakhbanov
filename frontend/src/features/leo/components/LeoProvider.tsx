"use client";

import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  use,
  useCallback,
  useMemo,
  useReducer,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { stopLabBlocks } from "@/features/lab/lib/registry";
import { hasSeenGreeting, markGreetingSeen } from "@/features/leo/lib/greeting-storage";
import { greeting, INITIAL, MAX_FRAGMENT, reduce, type LeoState } from "@/features/leo/lib/leo-state";
import { runTurn } from "@/features/leo/lib/leo-stream";
import type { TextBlock } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

export type LeoQuestion = { question: string; options: readonly string[] };

/**
 * Интерфейс состояния Leo.
 *
 * Потребители знают только эту форму: где живут сообщения — в редьюсере,
 * в сторе или на сервере — их не касается.
 */
type LeoContextValue = {
  state: LeoState;
  /** Вопрос к читателю, пока он не отвечен. */
  question: LeoQuestion | null;
  actions: {
    /**
     * Прикрепляет фрагмент статьи к полю ввода и открывает панель.
     *
     * Раньше выделение уходило вопросом немедленно — «Объясни этот фрагмент:
     * «…»», — и читатель, выделивший абзац, чтобы спросить «а откуда здесь
     * двойка», получал пересказ абзаца. Спрашивает пусть он сам.
     */
    attach: (fragment: string) => void;
    /** Снимает прикреплённый фрагмент. */
    detach: () => void;
    /** Ответ на вопрос: выбранный вариант или `null`, если читатель закрыл его. */
    answer: (choice: string | null) => void;
    /** Остановить начатую работу. Отмена — исход, а не сбой. */
    stop: () => void;
    open: () => void;
    close: () => void;
    toggle: () => void;
    ask: (question: string) => void;
    /** Заменяет вопрос читателя и переспрашивает: правка идёт в том же бабле. */
    editAsk: (turnId: string, question: string) => void;
    /** Повторяет последний вопрос — ответ заменяется новым. */
    retry: (turnId: string) => void;
    reset: () => void;
  };
};

const LeoContext = createContext<LeoContextValue | null>(null);

/** Доступ к состоянию Leo. Бросает, если провайдер не поднят выше по дереву. */
export function useLeo(): LeoContextValue {
  const value = use(LeoContext);
  if (!value) throw new Error("useLeo вызван вне LeoProvider");
  return value;
}

type LeoProviderProps = { locale: Locale; contextPostSlug?: string; children: ReactNode };

export function LeoProvider({ locale, contextPostSlug, children }: LeoProviderProps) {
  const [state, dispatch] = useReducer(reduce, INITIAL);
  // Маршрут и переходы: агент видит, где стоит читатель, и умеет его увести.
  const pathname = usePathname();
  const router = useRouter();
  // Тот же идентификатор, но доступный из уже запущенного потока. Поток живёт
  // дольше отрисовки, которая его начала, и видит только те значения, что
  // были при её замыкании; ref даёт ему текущее.
  const conversationId = useRef<string | null>(null);
  const status = locale === "en" ? "Analysing…" : "Анализирую запрос…";

  /**
   * Вопрос к читателю и тот, кто его ждёт.
   *
   * Вопрос — в состоянии: его рисует панель. Разрешение промиса — в ссылке:
   * перерисовки от него не зависят, а ход агента в это время стоит на
   * прерывании, и вернуть ответ надо именно тому вызову, который спросил.
   */
  /**
   * Чем оборвать начатый ход.
   *
   * Ссылка, а не состояние: кнопке «Стоп» перерисовки от неё не нужны, а
   * оборвать надо именно тот запрос, который сейчас идёт.
   */
  const aborter = useRef<AbortController | null>(null);

  const [question, setQuestion] = useState<LeoQuestion | null>(null);
  const waiting = useRef<((choice: string | null) => void) | null>(null);

  const askReader = useCallback(
    (text: string, options: readonly string[]) =>
      new Promise<string | null>((resolve) => {
        waiting.current = resolve;
        setQuestion({ question: text, options });
        // Вопрос живёт репликой в разговоре, а разговор виден только в
        // открытой панели. Читатель вправе свернуть её посреди хода —
        // спрашивать в свёрнутой всё равно что не спрашивать вовсе.
        dispatch({ type: "opened" });
      }),
    [],
  );

  /**
   * Остановка по просьбе читателя.
   *
   * Три вещи разом, потому что §11 требует отмены сквозной: обрывается поток
   * ответа, останавливается счёт в блоках, которые агент успел запустить, и
   * серверу уходит отдельная просьба — не обрыв соединения. Обрыв ничего не
   * гарантирует: вкладку могли закрыть, сеть могла моргнуть. А читателю нужно,
   * чтобы работа прекратилась и след её остался в журнале.
   */
  const stop = useCallback(() => {
    aborter.current?.abort();
    stopLabBlocks();

    const id = conversationId.current;
    if (id === null) return;
    void fetch(`/api/v1/leo/cancel?locale=${locale}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conversation_id: id }),
      // Просьба должна доехать, даже если читатель тут же уходит со страницы.
      keepalive: true,
    });
  }, [locale]);

  const answer = useCallback((choice: string | null) => {
    setQuestion(null);
    waiting.current?.(choice);
    waiting.current = null;
  }, []);

  /**
   * Приветствие показывается один раз за браузер и только при первом открытии
   * панели: отмечать его при монтировании нельзя — оно сгорало бы на страницах,
   * где читатель Leo так и не открыл. Новый диалог начинается без него, пустой
   * чат не выглядит сиротливо — вместо реплик там подсказки-чипы.
   */
  const revealGreeting = useCallback(() => {
    if (hasSeenGreeting(locale)) return;
    markGreetingSeen(locale);
    dispatch({ type: "greeted", turn: greeting(locale) });
  }, [locale]);

  // Ход агента читает свежие значения на каждом вызове: окружение собирается
  // заново при каждом вопросе, как раньше их видело замыкание.
  const streamAnswer = (question: string) =>
    runTurn(question, {
      locale,
      pathname,
      contextPostSlug,
      dispatch,
      conversationId,
      aborter,
      navigate: router.push,
      askReader,
      answer,
    });

  const ask = useCallback(
    (question: string) => {
      const trimmed = question.trim();
      if (!trimmed || state.isThinking) return;

      const asked: TextBlock = { type: "text", role: "user", text: trimmed };
      dispatch({ type: "asked", turn: { id: `u-${Date.now()}`, blocks: [asked] }, status });
      void streamAnswer(trimmed);
    },
    // streamAnswer читает свежие значения через замыкание на каждом вызове.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state.isThinking, status],
  );

  const editAsk = useCallback(
    (turnId: string, question: string) => {
      const trimmed = question.trim();
      if (!trimmed || state.isThinking) return;

      const asked: TextBlock = { type: "text", role: "user", text: trimmed };
      dispatch({ type: "edited", turnId, turn: { id: turnId, blocks: [asked] }, status });
      void streamAnswer(trimmed);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state.isThinking, status],
  );

  const retry = useCallback(
    (turnId: string) => {
      if (state.isThinking) return;
      const index = state.turns.findIndex((turn) => turn.id === turnId);
      if (index < 1) return;
      const question = state.turns[index - 1].blocks.find(
        (block): block is TextBlock => block.type === "text" && block.role === "user",
      );
      if (!question) return;

      dispatch({ type: "retried", index, status });
      void streamAnswer(question.text);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state.isThinking, state.turns, status],
  );

  const value = useMemo<LeoContextValue>(
    () => ({
      state,
      question,
      actions: {
        attach: (fragment: string) => {
          const trimmed = fragment.trim().slice(0, MAX_FRAGMENT);
          if (!trimmed) return;
          revealGreeting();
          dispatch({ type: "attached", fragment: trimmed });
        },
        detach: () => dispatch({ type: "detached" }),
        answer,
        stop,
        open: () => {
          revealGreeting();
          dispatch({ type: "opened" });
        },
        close: () => dispatch({ type: "closed" }),
        toggle: () => {
          if (!state.isOpen) revealGreeting();
          dispatch({ type: "toggled" });
        },
        ask,
        editAsk,
        retry,
        reset: () => {
          conversationId.current = null;
          dispatch({ type: "cleared" });
        },
      },
    }),
    [state, question, answer, stop, ask, editAsk, retry, revealGreeting],
  );

  return <LeoContext value={value}>{children}</LeoContext>;
}
