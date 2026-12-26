"use client";

import { useEffect, useRef, useState } from "react";

import { useLabApi } from "../api/LabApiProvider";
import type { InputOutput, LabLanguage } from "../types";

/**
 * Поле ввода посреди счёта: ячейка дошла до `input()` и ждёт ответа.
 *
 * Приглашение стоит над полем, а не печатается в вывод, и ответ в вывод тоже
 * не идёт. Терминал печатает набранное потому, что это единственное место,
 * где его видно; здесь оно стоит в поле, и эхо превращалось бы в двойника —
 * `a = input()` с `print(a)` показывал бы один и тот же ответ дважды подряд.
 *
 * Отправленное поле исчезает: ячейка уже не ждёт, а вопрос, на который
 * ответили, ничего не добавляет к тому, что напечатает сам код.
 */

export type InputPromptProps = {
  output: InputOutput;
  label: string;
  /** Сессия, чья ячейка спрашивает. Без неё отвечать некуда. */
  session?: { id: string; language: LabLanguage };
};

export function InputPrompt({ output, label, session }: InputPromptProps) {
  const api = useLabApi();
  const field = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [sent, setSent] = useState(false);

  // Каретка сама встаёт в поле: ячейка стоит и ждёт именно этого, а искать
  // мышью, куда писать, посреди счёта — лишний шаг.
  useEffect(() => field.current?.focus(), []);

  const usable = api.sendInput !== undefined && session !== undefined;

  const send = () => {
    if (!usable || sent) return;
    setSent(true);
    void api.sendInput?.({
      language: session.language,
      session_id: session.id,
      text,
    });
  };

  if (sent) return null;

  return (
    <form
      className="flex flex-wrap items-center gap-2 px-4 py-3"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      {output.prompt === "" ? null : (
        <span className="lab-out whitespace-pre-wrap">{output.prompt}</span>
      )}
      <input
        ref={field}
        value={text}
        onChange={(event) => setText(event.target.value)}
        disabled={!usable}
        aria-label={output.prompt === "" ? label : output.prompt}
        className="lab-out min-w-40 flex-1 rounded-[8px] border border-[var(--color-accent)] bg-[var(--color-bg)] px-2.5 py-1.5 outline-none"
      />
      <button
        type="submit"
        disabled={!usable}
        className="rounded-[8px] bg-[var(--color-accent)] px-3 py-1.5 text-[12.5px] font-bold text-[var(--color-bg)] disabled:opacity-40"
      >
        {label}
      </button>
    </form>
  );
}
