"use client";

import type { Locale } from "@/shared/api/types";

import { blockById } from "../../../lib/studio-lesson";
import { type Item, say } from "../../../lib/studio-lesson-model";
import { Bar, Button, Frame, Ink, Note, Rita, Row, Track } from "./Panel";
import { ChoiceAnswer, MultiAnswer, NumberAnswer, SpotAnswer } from "./QuizAnswers";
import { QuizVerdict } from "./QuizVerdict";
import { isReady, judge } from "./quiz-judge";
import { type Phase, useQuiz } from "./useQuiz";

/**
 * Задания урока: выбор, множественный выбор, число и поиск вранья в записке.
 *
 * Приспособление к читателю здесь намеренно скромное. Ошибка не отнимает
 * попытку и не закрывает задание — она показывает разбор именно того варианта,
 * который выбрали, потому что «неверно» ничему не учит, а «вы сравнили длину и
 * забыли направление» учит. Вторая ошибка подряд добавляет подсказку, а после
 * любой ошибки в конец блока встаёт запасное задание того же вида: пропустить
 * тему, споткнувшись на ней один раз, не получится.
 *
 * Ответы не зашиты в компонент: он берёт их из `studio-lesson.ts`, где их
 * проверяют тесты.
 */

const T = {
  ru: {
    check: "Ответить",
    next: "Дальше",
    hint: "Подсказка",
    done: "Блок пройден.",
    clean: "Блок пройден без единой ошибки.",
    progress: "Пройдено заданий",
    miss: "Не сходится.",
    spare: "Раз уж споткнулись — вот ещё один такой же.",
    pick: "Выберите вариант",
    lie: "Щёлкните по неверному утверждению",
  },
  en: {
    check: "Answer",
    next: "Next",
    hint: "Hint",
    done: "Block complete.",
    clean: "Block complete, not a single mistake.",
    progress: "Tasks completed",
    miss: "Does not add up.",
    spare: "Since you stumbled — here is one more of the same kind.",
    pick: "Pick an option",
    lie: "Click the statement that is wrong",
  },
} as const;

export function QuizBoard({ locale, options }: { readonly locale: Locale; readonly options: Record<string, unknown> }) {
  const block = blockById(options["id"]);
  const t = locale === "en" ? T.en : T.ru;
  const quiz = useQuiz(block);
  const { queue, item, step, phase, misses, slipped, chosen, typed, land } = quiz;

  if (block === undefined) return null;

  if (item === undefined) {
    return (
      <Frame>
        <Bar>
          <Track done={queue.length} total={queue.length} label={t.progress} />
          <Note tone="good">{slipped ? t.done : t.clean}</Note>
        </Bar>
      </Frame>
    );
  }

  // Принадлежность проверяется для каждого варианта и в разметке, и в разборе,
  // поэтому список выбранного один раз превращается во множество.
  const picked = new Set(chosen);

  const check = () => {
    const ok = judge(item, picked, typed);
    if (ok !== null) land(ok);
  };

  return (
    <Frame>
      <Bar>
        <Track done={step} total={queue.length} label={t.progress} />
        <p className="sw-ask">
          <Ink text={say(item.prompt, locale)} />
        </p>

        <QuizAnswer item={item} locale={locale} phase={phase} picked={picked} typed={typed} quiz={quiz} />

        {item.kind === "multi" || item.kind === "number" ? (
          <Row>
            <Button onClick={check} kind="solid" disabled={!isReady(item, chosen, typed) || phase === "right"}>
              {t.check}
            </Button>
          </Row>
        ) : null}

        <QuizVerdict item={item} locale={locale} phase={phase} chosen={chosen} picked={picked} />

        {phase === "wrong" && misses > 1 ? (
          <Note tone="plain">
            {t.hint}: <Ink text={say(item.hint, locale)} />
          </Note>
        ) : null}

        {phase === "right" ? (
          <>
            <Rita locale={locale}>
              <Ink text={say(item.recap, locale)} />
            </Rita>
            {step + 1 < queue.length ? (
              <Row>
                <Button onClick={quiz.advance} kind="solid">
                  {t.next}
                </Button>
              </Row>
            ) : null}
            {step + 1 === queue.length && slipped && block.spare !== undefined && step + 1 === queue.length ? null : null}
          </>
        ) : null}

        {phase === "right" && step + 1 === queue.length ? <Note tone="good">{slipped ? t.done : t.clean}</Note> : null}

        {slipped && block.spare !== undefined && step + 1 === block.items.length && phase === "right" ? (
          <Note tone="plain">{t.spare}</Note>
        ) : null}
      </Bar>
    </Frame>
  );
}

/** Ответ задания: вид задания выбирает свой компонент. */
function QuizAnswer({
  item,
  locale,
  phase,
  picked,
  typed,
  quiz,
}: {
  readonly item: Item;
  readonly locale: Locale;
  readonly phase: Phase;
  readonly picked: ReadonlySet<string>;
  readonly typed: readonly string[];
  readonly quiz: ReturnType<typeof useQuiz>;
}) {
  const pick = (id: string, ok: boolean) => {
    quiz.setChosen([id]);
    quiz.land(ok);
  };
  switch (item.kind) {
    case "choice":
      return <ChoiceAnswer item={item} locale={locale} phase={phase} picked={picked} onPick={pick} />;
    case "multi":
      return (
        <MultiAnswer
          item={item}
          locale={locale}
          phase={phase}
          picked={picked}
          onToggle={(id) =>
            quiz.setChosen((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
          }
        />
      );
    case "number":
      return (
        <NumberAnswer
          item={item}
          locale={locale}
          phase={phase}
          typed={typed}
          onType={(i, value) => {
            const next = [...typed];
            next[i] = value;
            quiz.setTyped(next);
            quiz.setPhase("asking");
          }}
        />
      );
    case "spot":
      return <SpotAnswer item={item} locale={locale} phase={phase} picked={picked} onPick={pick} />;
  }
}
