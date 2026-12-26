import { useCallback, useMemo, useState } from "react";

import type { Block, Item } from "../../../lib/studio-lesson-model";

export type Phase = "asking" | "wrong" | "right";

/**
 * Ход блока заданий: какое задание сейчас, что выбрано и введено, сколько
 * было ошибок и встало ли в конец запасное задание.
 */
export function useQuiz(block: Block | undefined) {
  const [step, setStep] = useState(0);
  const [phase, setPhase] = useState<Phase>("asking");
  const [misses, setMisses] = useState(0);
  const [slipped, setSlipped] = useState(false);
  const [chosen, setChosen] = useState<readonly string[]>([]);
  const [typed, setTyped] = useState<readonly string[]>([]);

  // Запасное задание появляется в очереди ровно тогда, когда читатель уже
  // ошибся: без ошибки оно было бы лишним повтором.
  const queue = useMemo<readonly Item[]>(() => {
    if (block === undefined) return [];
    const spare = block.spare;
    return slipped && spare !== undefined ? [...block.items, spare] : block.items;
  }, [block, slipped]);

  const reset = useCallback(() => {
    setPhase("asking");
    setMisses(0);
    setChosen([]);
    setTyped([]);
  }, []);

  const advance = useCallback(() => {
    setStep((n) => n + 1);
    reset();
  }, [reset]);

  const land = useCallback((ok: boolean) => {
    if (ok) {
      setPhase("right");
      return;
    }
    setPhase("wrong");
    setMisses((n) => n + 1);
    setSlipped(true);
  }, []);

  return {
    queue,
    item: queue[step],
    step,
    phase,
    misses,
    slipped,
    chosen,
    typed,
    setChosen,
    setTyped,
    setPhase,
    advance,
    land,
  };
}
