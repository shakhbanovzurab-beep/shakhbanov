"use client";

import type { Locale } from "@/shared/api/types";

import { FINAL_FROM, FINAL_SPAN as SPAN, FINAL_TO } from "../../../lib/studio-scenes";
import { sub } from "../../../lib/vectors";
import { Arrow, Craft } from "./Marks";
import { Chart } from "./Stage";
import { Frame, Rita } from "./Panel";
import { QuizBoard } from "./QuizBoard";

/**
 * Сдача: монтажный лист перед глазами и разбор в четыре шага.
 *
 * Своей логики у блока нет — задания те же, что везде, и проходятся тем же
 * кодом. Отличается только то, что над ними висит картинка, с которой
 * читатель снимает числа сам: в финале ему никто их не диктует. Стрелка на
 * ней намеренно нарисована — прятать её значило бы проверять умение считать
 * по клеткам, а урок не об этом.
 */

const T = {
  ru: {
    title: "Монтажный лист: кадр 61 и кадр 62",
    lead: "Одиннадцать утра, материал уходит на фестиваль. Остался один перелёт. Снимайте числа с листа — диктовать их больше некому, Лёва в Кемерове.",
  },
  en: {
    title: "The sheet: frame 61 and frame 62",
    lead: "Eleven in the morning, the reel ships to the festival. One flight left. Read the numbers off the sheet — there is nobody left to dictate them, Lyova is out of town.",
  },
} as const;

export function FinalBoard({ locale }: { readonly locale: Locale }) {
  const t = locale === "en" ? T.en : T.ru;
  const v = sub(FINAL_TO, FINAL_FROM);
  const heading = Math.atan2(v.y, v.x);

  return (
    <>
      <Frame>
        <Chart span={SPAN} title={t.title}>
          <Craft span={SPAN} at={FINAL_FROM} heading={heading} tone="ghost" label="61" />
          <Arrow span={SPAN} from={FINAL_FROM} to={FINAL_TO} tone="accent" dashed />
          <Craft span={SPAN} at={FINAL_TO} heading={heading} tone="accent" label="62" />
        </Chart>
        <div className="sw-bar">
          <Rita locale={locale}>{t.lead}</Rita>
        </div>
      </Frame>
      <QuizBoard locale={locale} options={{ id: "boss" }} />
    </>
  );
}
