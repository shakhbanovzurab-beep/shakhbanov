"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef } from "react";

import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { LeoFace } from "./LeoFace";
import { useLeo } from "./LeoProvider";

/**
 * Плавающая кнопка Leo.
 *
 * Кнопка примонтирована в макете сайта и потому попадает на каждую страницу.
 * Тело панели — нет: оно грузится в тот момент, когда панель открывают.
 *
 * Разделение сделано по измерению, а не по вкусу. В общий клиентский бандл
 * через панель приезжали отрисовщик блоков, подсветка кода, таблицы, графики и
 * KaTeX — только последний весит 82 килобайта сжатыми. Формулы в статьях
 * собирает сервер, так что весь этот код нужен исключительно ответам агента, а
 * их видит лишь тот, кто открыл панель и задал вопрос.
 *
 * `ssr: false` намеренно: диалог живёт в состоянии браузера, серверу отрисовать
 * его нечем, и предварительная отрисовка дала бы пустую разметку и лишний
 * обход гидратации.
 */
const LeoDialog = dynamic(
  () => import("./LeoDialog").then((module) => module.LeoDialog),
  { ssr: false },
);

export function LeoPanel({ locale }: { locale: Locale }) {
  const { state, actions } = useLeo();
  const t = getDictionary(locale);

  // Глаза сужаются, когда панель открыта, и почти закрываются на время ответа.
  const eyeHeight = state.isOpen ? 3 : state.isThinking ? 4 : 9;

  // Панель закрыли изнутри — крестиком или Escape — и фокус остался на
  // исчезнувшей кнопке, то есть нигде. Возвращаем его кнопке Leo: на телефоне
  // она была скрыта под панелью и появилась снова. Закрыли самой кнопкой —
  // фокус и так на ней, трогать нечего.
  const fabRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(state.isOpen);
  useEffect(() => {
    if (wasOpen.current && !state.isOpen && document.activeElement === document.body) {
      fabRef.current?.focus();
    }
    wasOpen.current = state.isOpen;
  }, [state.isOpen]);

  return (
    <div className="leo-wrap fixed right-6 bottom-6 z-[95] flex flex-col items-end gap-3.5">
      {state.isOpen ? <LeoDialog locale={locale} /> : null}

      <button
        ref={fabRef}
        type="button"
        onClick={actions.toggle}
        aria-expanded={state.isOpen}
        className="leo-fab relative flex h-[52px] items-center gap-[11px] rounded-full bg-[var(--color-text)] pr-5 pl-4 text-[15px] font-bold text-[var(--color-bg)] shadow-[var(--shadow-lg)]"
      >
        <LeoFace size={28} eyeHeight={eyeHeight} radius="999px" gap={5} />
        <span className="fab-label">{state.isOpen ? t.leoHide : "Leo"}</span>
      </button>
    </div>
  );
}
