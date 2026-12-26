"use client";

import type { Locale } from "@/shared/api/types";

import { type Item, say } from "../../../lib/studio-lesson-model";
import { Ink, Note } from "./Panel";
import type { Phase } from "./useQuiz";

/** Разбор: у выбора — про выбранный вариант, у остальных — общий. */
export function QuizVerdict({
  item,
  locale,
  phase,
  chosen,
  picked,
}: {
  readonly item: Item;
  readonly locale: Locale;
  readonly phase: Phase;
  readonly chosen: readonly string[];
  readonly picked: ReadonlySet<string>;
}) {
  if (phase === "asking") return null;
  if (item.kind === "choice") {
    const picked = item.options.find((o) => o.id === chosen[0]);
    if (picked === undefined) return null;
    return <Note tone={picked.correct ? "good" : "bad"}>{<Ink text={say(picked.why, locale)} />}</Note>;
  }
  if (item.kind === "spot") {
    const claim = item.claims.find((c) => c.text.ru === chosen[0]);
    if (claim === undefined) return null;
    return <Note tone={claim.bad ? "good" : "bad"}>{<Ink text={say(claim.why, locale)} />}</Note>;
  }
  if (item.kind === "multi") {
    return (
      <div className="sw-whys">
        {item.options.flatMap((o) =>
          o.correct || picked.has(o.id)
            ? [
                <Note key={o.id} tone={o.correct === picked.has(o.id) ? "good" : "bad"}>
                  <Ink text={say(o.why, locale)} />
                </Note>,
              ]
            : [],
        )}
      </div>
    );
  }
  return phase === "right" ? null : <Note tone="bad">{<Ink text={say(item.miss, locale)} />}</Note>;
}
