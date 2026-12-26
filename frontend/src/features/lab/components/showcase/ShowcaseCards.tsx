import Link from "next/link";

import { EXECUTORS, PIPELINE, type ToolCardData } from "./cards";
import { OpenLeoButton } from "./OpenLeoButton";
import { ToolCard, ToolSection } from "./ToolSection";

/**
 * Инструменты без своего блока: исполнители, данные, Лео и конвейер выпуска.
 *
 * Диктору досталась ссылка, а не плеер: панель прослушивания ведёт подсветку
 * по предложениям статьи, и без текста статьи она показала бы не то, что
 * видит слушатель.
 */

const VOICED_ARTICLE = "/blog/lebon-psihologiya-narodov-i-mass";

function CardGrid({ cards }: { cards: readonly ToolCardData[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {cards.map((card) => (
        <ToolCard key={card.code} code={card.code} kind={card.kind} about={card.about}>
          {card.seen ? <p className="m-0 text-[13px] leading-[1.5] opacity-70">{card.seen}</p> : null}
          {card.command ? (
            <pre className="m-0 overflow-x-auto rounded-[10px] bg-[var(--color-code-bg)] px-3 py-2 font-mono text-[12.5px] whitespace-pre-wrap">
              {card.command}
            </pre>
          ) : null}
        </ToolCard>
      ))}
    </div>
  );
}

export function ShowcaseExecutors() {
  return (
    <ToolSection
      id="ispolniteli"
      code="Исполнители и данные"
      kind="без своего блока"
      about="Где считается код и откуда берутся данные. На странице их не видно отдельно: имя исполнителя стоит вторым в имени блока — «Пульт на Архиве»."
    >
      <CardGrid cards={EXECUTORS} />
    </ToolSection>
  );
}

export function ShowcaseLeo() {
  return (
    <ToolSection
      id="leo"
      code="Лео"
      kind="агент · чат на каждой странице"
      about="Единственный инструмент, который сам решает, что делать дальше: читает задание, проверяет решение, запускает код и управляет блоками этой страницы — «реши Зачёт на Архиве», «добавь ячейку в Тетрадь»."
    >
      <OpenLeoButton />
    </ToolSection>
  );
}

export function ShowcasePipeline() {
  return (
    <ToolSection
      id="vypusk"
      code="Конвейер выпуска"
      kind="команды автора"
      about="Читатель их не видит — только результат. Запускаются на сервере командой."
    >
      <CardGrid cards={PIPELINE} />
      <p className="mt-4 text-[14px] opacity-75">
        Работу Диктора можно послушать в статье{" "}
        <Link href={VOICED_ARTICLE}>«Психология народов и масс»</Link> — кнопка «Слушать» под заголовком.
      </p>
    </ToolSection>
  );
}
