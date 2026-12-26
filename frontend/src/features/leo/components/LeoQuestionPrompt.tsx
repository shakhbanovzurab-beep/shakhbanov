"use client";

import { useEffect, useRef } from "react";

import { useLeo } from "./LeoProvider";

/**
 * Вопрос агента читателю — репликой в разговоре.
 *
 * Два повода, один вид: агент спрашивает, что делать дальше, или просит
 * разрешения на то, что теряет работу читателя — перезапись кода, удаление
 * ячейки, перезапуск ядра, запись в заметки.
 *
 * Живёт в потоке реплик, а не карточкой поверх панели. Разговор идёт здесь, и
 * вопрос — его часть: он встаёт следом за тем, что агент только что сказал, и
 * читается как продолжение, а не как окно, выскочившее сбоку. Панель при этом
 * открывается сама: спрашивать в закрытой — всё равно что не спрашивать.
 *
 * Раньше подтверждения шли через штатный `confirm` браузера. У него было одно
 * достоинство — его нельзя пропустить, — и два недостатка: он умеет только
 * «да или нет», а `ask_user` спрашивает выбором из вариантов, и он блокирует
 * вкладку целиком, включая тот самый блок, о котором спрашивает.
 */
export function LeoQuestionPrompt({ skipLabel }: { skipLabel: string }) {
  const { question, actions } = useLeo();
  const first = useRef<HTMLButtonElement | null>(null);

  // Фокус на первом варианте: вопрос появляется сам, без нажатия читателя, и
  // добираться до него клавиатурой пришлось бы через всю страницу.
  useEffect(() => {
    if (question) first.current?.focus();
  }, [question]);

  if (!question) return null;

  return (
    <div className="flex max-w-[88%] min-w-0 flex-col gap-2.5 self-start rounded-[16px_16px_16px_5px] border border-[var(--color-divider)] bg-[var(--color-surface)] px-[15px] py-3">
      <p className="text-[15px] leading-[1.55]">{question.question}</p>

      <div className="flex flex-wrap gap-2">
        {question.options.map((option, index) => (
          <button
            key={option}
            type="button"
            ref={index === 0 ? first : null}
            onClick={() => actions.answer(option)}
            className="rounded-full bg-[var(--color-accent)] px-3.5 py-1.5 text-[13px] font-bold text-[var(--color-on-accent)] transition-[filter] hover:brightness-95"
          >
            {option}
          </button>
        ))}

        {/* Закрыть вопрос — тоже ответ: агент получит квитанцию «не ответил»
            и продолжит без догадок о том, чего читатель не сказал. */}
        <button
          type="button"
          onClick={() => actions.answer(null)}
          className="rounded-full px-3.5 py-1.5 text-[13px] font-bold opacity-55 transition-opacity hover:opacity-100"
        >
          {skipLabel}
        </button>
      </div>
    </div>
  );
}
