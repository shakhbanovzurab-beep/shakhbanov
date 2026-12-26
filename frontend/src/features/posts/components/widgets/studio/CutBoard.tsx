"use client";

import { type PointerEvent as ReactPointerEvent, useCallback, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { same, shift, type Pt } from "../../../lib/vectors";
import { CUT_REFERENCE, CUT_SPAN as SPAN, CUT_TAKES } from "../../../lib/studio-scenes";
import { say } from "../../../lib/studio-lesson-model";
import { Arrow } from "./Marks";
import { Sheet } from "./Stage";
import { Bar, Button, Frame, Note, Rita, Row } from "./Panel";

/**
 * Монтажный лист: шесть карточек, две корзины и ни одной подписи с числами.
 *
 * Читатель раскладывает дубли на «тот же» и «другой» до того, как узнаёт про
 * координаты, — то есть пользуется определением равенства раньше, чем получает
 * его на руки. Ловушки устроены одинаково: у каждой совпадает ровно одна
 * характеристика из двух, и глаз достраивает вторую сам.
 *
 * Раскладывать можно перетаскиванием и кнопками. Вторая дорога не украшение:
 * перетаскивание недоступно с клавиатуры, а урок должен проходиться целиком.
 */

type Bin = "same" | "other";

const T = {
  ru: {
    lead: "Опорный дубль слева. Разложите шесть карточек: где то же самое движение, а где подмена. Координат тут нет намеренно — сравнивайте тем же, чем сравнивали бы на монтажном столе.",
    reference: "Опорный дубль",
    tray: "Не разобрано",
    same: "Тот же дубль",
    other: "Другой дубль",
    check: "Сверить с опорным",
    recheck: "Сверить ещё раз",
    align: "Свести все стрелки в одну точку",
    unalign: "Вернуть стрелки на места",
    toSame: "в «тот же»",
    toOther: "в «другой»",
    card: "Карточка с дублем",
    allRight: "Все шесть на месте. Заметьте, чем вы на самом деле пользовались: длиной и направлением. Больше ни одного признака в дело не пошло.",
    someWrong: "Не всё. Красным помечены карточки, попавшие не туда, — разбор под каждой. Можно переложить и сверить снова.",
    aligned: "Все стрелки отложены из одной точки. Равные легли друг на друга полностью — это и есть проверка, которой не мешает место на листе.",
  },
  en: {
    lead: "The reference take is on the left. Sort six cards: which is the same motion and which is a substitution. There are no coordinates here on purpose — compare the way you would at the desk.",
    reference: "Reference take",
    tray: "Unsorted",
    same: "Same take",
    other: "Different take",
    check: "Check against the reference",
    recheck: "Check again",
    align: "Draw every arrow from one point",
    unalign: "Put the arrows back",
    toSame: "to «same»",
    toOther: "to «different»",
    card: "A take card",
    allRight: "All six in place. Note what you actually used: length and direction. Not one other property entered into it.",
    someWrong: "Not quite. The cards marked red went to the wrong bin — the reasoning is under each. You can move them and check again.",
    aligned: "Every arrow now starts from one point. The equal ones landed exactly on top of each other — that is the check that does not care where on the sheet a vector sits.",
  },
} as const;

const ORIGIN: Pt = { x: -2, y: -1 };

/** Карточка по её идентификатору: перебором к ней обращаются на каждый разбор. */
const BY_ID = new Map(CUT_TAKES.map((take) => [take.id, take]));

export function CutBoard({ locale }: { readonly locale: Locale }) {
  const t = locale === "en" ? T.en : T.ru;
  const [bins, setBins] = useState<Readonly<Record<string, Bin | undefined>>>({});
  const [checked, setChecked] = useState(false);
  const [aligned, setAligned] = useState(false);
  const [held, setHeld] = useState<{ id: string; x: number; y: number } | null>(null);

  const sameBox = useRef<HTMLDivElement>(null);
  const otherBox = useRef<HTMLDivElement>(null);

  const put = useCallback((id: string, bin: Bin | undefined) => {
    setBins((prev) => ({ ...prev, [id]: bin }));
    setChecked(false);
  }, []);

  const grab = useCallback((event: ReactPointerEvent<HTMLDivElement>, id: string) => {
    // Пером и пальцем таскают ту же карточку, что и мышью: захват указателя
    // держит события на карточке, даже когда палец уходит за её край.
    event.currentTarget.setPointerCapture(event.pointerId);
    setHeld({ id, x: event.clientX, y: event.clientY });
  }, []);

  const drag = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (held === null) return;
      setHeld({ id: held.id, x: event.clientX, y: event.clientY });
    },
    [held],
  );

  const drop = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (held === null) return;
      const inside = (node: HTMLDivElement | null): boolean => {
        if (node === null) return false;
        const r = node.getBoundingClientRect();
        return (
          event.clientX >= r.left && event.clientX <= r.right && event.clientY >= r.top && event.clientY <= r.bottom
        );
      };
      if (inside(sameBox.current)) put(held.id, "same");
      else if (inside(otherBox.current)) put(held.id, "other");
      setHeld(null);
    },
    [held, put],
  );

  const verdict = useCallback((id: string): boolean | null => {
    const take = BY_ID.get(id);
    const bin = bins[id];
    if (take === undefined || bin === undefined) return null;
    // Правильность не записана в карточке флажком: она пересчитывается тем же
    // определением равенства, которое читатель разбирает в тексте.
    const equal = same(take.move, CUT_REFERENCE);
    return equal === (bin === "same");
  }, [bins]);

  const sorted = CUT_TAKES.every((c) => bins[c.id] !== undefined);
  const allRight = checked && CUT_TAKES.every((c) => verdict(c.id) === true);

  const card = (id: string) => {
    const take = BY_ID.get(id);
    if (take === undefined) return null;
    const ok = checked ? verdict(id) : null;
    const from = aligned ? ORIGIN : take.from;
    const tone = ok === null ? "ink" : ok ? "good" : "bad";
    const lifted = held?.id === id;

    return (
      <div
        key={id}
        className={`sw-card${ok === null ? "" : ok ? " sw-card-good" : " sw-card-bad"}${lifted ? " sw-card-held" : ""}`}
        onPointerDown={(e) => grab(e, id)}
        onPointerMove={drag}
        onPointerUp={drop}
        onPointerCancel={() => setHeld(null)}
        style={lifted ? { touchAction: "none" } : undefined}
      >
        <Sheet span={SPAN} title={t.card} compact>
          <Arrow span={SPAN} from={from} to={shift(from, take.move)} tone={tone} />
        </Sheet>
        <div className="sw-card-acts">
          <button
            type="button"
            className={bins[id] === "same" ? "sw-chip sw-chip-on" : "sw-chip"}
            onClick={() => put(id, bins[id] === "same" ? undefined : "same")}
            aria-label={`${t.card} ${t.toSame}`}
          >
            {t.same}
          </button>
          <button
            type="button"
            className={bins[id] === "other" ? "sw-chip sw-chip-on" : "sw-chip"}
            onClick={() => put(id, bins[id] === "other" ? undefined : "other")}
            aria-label={`${t.card} ${t.toOther}`}
          >
            {t.other}
          </button>
        </div>
        {checked && ok !== null ? <p className="sw-card-why">{say(take.why, locale)}</p> : null}
      </div>
    );
  };

  const inBin = (bin: Bin) => CUT_TAKES.flatMap((c) => (bins[c.id] === bin ? [card(c.id)] : []));
  const loose = CUT_TAKES.flatMap((c) => (bins[c.id] === undefined ? [card(c.id)] : []));

  return (
    <Frame>
      <Bar>
        <Rita locale={locale}>{t.lead}</Rita>

        <div className="sw-ref">
          <span className="sw-ref-name">{t.reference}</span>
          <Sheet span={SPAN} title={t.reference} compact>
            <Arrow span={SPAN} from={ORIGIN} to={shift(ORIGIN, CUT_REFERENCE)} tone="accent" />
          </Sheet>
        </div>

        <div className="sw-tray">
          <span className="sw-bin-name">{t.tray}</span>
          <div className="sw-bin-cards">{loose}</div>
        </div>

        <div className="sw-bins">
          <div className="sw-bin sw-bin-same" ref={sameBox}>
            <span className="sw-bin-name">{t.same}</span>
            <div className="sw-bin-cards">{inBin("same")}</div>
          </div>
          <div className="sw-bin sw-bin-other" ref={otherBox}>
            <span className="sw-bin-name">{t.other}</span>
            <div className="sw-bin-cards">{inBin("other")}</div>
          </div>
        </div>

        <Row>
          <Button onClick={() => setChecked(true)} kind="solid" disabled={!sorted}>
            {checked ? t.recheck : t.check}
          </Button>
          {allRight ? <Button onClick={() => setAligned((v) => !v)}>{aligned ? t.unalign : t.align}</Button> : null}
        </Row>

        {checked ? <Note tone={allRight ? "good" : "bad"}>{allRight ? t.allRight : t.someWrong}</Note> : null}
        {aligned ? <Note tone="plain">{t.aligned}</Note> : null}
      </Bar>
    </Frame>
  );
}
