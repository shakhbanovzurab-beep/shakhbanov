/** Разговор с читателем: подтверждения, вопрос посреди хода и запись в заметки. */

import { declined } from "@/features/leo/lib/command-receipts";
import { commandText } from "@/features/leo/lib/command-text";
import type { CommandOutcome, LeoCommand } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

type Navigator = (href: string) => void;

/**
 * Спросить читателя и дождаться ответа.
 *
 * Возвращает выбранный вариант или `null`, если читатель закрыл вопрос.
 * Асинхронно, потому что спрашивает панель, а не браузер: диалог надо
 * отрисовать и дождаться нажатия. Передаётся снаружи — модуль остаётся
 * проверяемым, а панель остаётся единственным местом, которое умеет
 * разговаривать с человеком.
 */
export type Ask = (question: string, options: readonly string[]) => Promise<string | null>;

/** Всё, что исполнению команды нужно знать о читателе и его странице. */
export type CommandEnvironment = {
  locale: Locale;
  navigate: Navigator;
  ask: Ask;
  /** Слаг материала: заметка привязывается к нему. */
  articleSlug?: string;
};

/**
 * Подтверждение: тот же диалог, но ответ сводится к «да» или «нет».
 *
 * Согласие и отказ — на языке страницы, и ответ разбирается по тем же строкам.
 */
export async function confirmed(ask: Ask, question: string, locale: Locale): Promise<boolean> {
  const { yes, no } = commandText(locale);
  return (await ask(question, [yes, no])) === yes;
}

/** Столько принимает эндпоинт заметок. */
const MAX_NOTE_TEXT = 2000;

/**
 * Разговор с читателем: вопрос посреди хода и запись в его заметки.
 *
 * Обе команды ждут человека, и обе исполняются здесь, а не на сервере.
 * Заметка пишется запросом из этой же вкладки — то есть в сессии читателя, от
 * его имени и с его согласия. Иначе это была бы запись в аккаунт, сделанная
 * агентом, а такого права у него нет.
 */
export async function talked(
  command: LeoCommand,
  environment: CommandEnvironment,
): Promise<CommandOutcome | null> {
  const { locale } = environment;
  const say = commandText(locale);
  switch (command.type) {
    case "ask_user": {
      const answer = await environment.ask(command.question, command.options);
      return answer === null
        ? { ok: false, note: say.unanswered }
        : { ok: true, note: say.chose(answer) };
    }

    case "record_note": {
      if (environment.articleSlug === undefined) return { ok: false, note: say.noteNowhere };
      if (!(await confirmed(environment.ask, say.noteAsk, locale))) return declined(locale);

      // Слаг принадлежит языковой версии: без языка бэкенд искал бы
      // английский слаг среди русских и заметку не нашёл бы куда привязать.
      const response = await fetch(`/api/v1/notes/?locale=${locale}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          post_slug: environment.articleSlug,
          text: command.text.slice(0, MAX_NOTE_TEXT),
          comment: command.comment,
        }),
      });
      return response.ok ? { ok: true, note: say.noteSaved } : { ok: false, note: say.noteFailed };
    }

    default:
      return null;
  }
}
