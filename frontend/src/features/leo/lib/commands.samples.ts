import {
  registerLabBlock,
  type LabBlockHandle,
  type LabBlockSnapshot,
  type LabCommand,
  type LabCommandOutcome,
} from "@/features/lab/lib/registry";

export const registered: (() => void)[] = [];

export function block(patch: Partial<LabBlockSnapshot> = {}): LabBlockSnapshot {
  return {
    id: "b1",
    kind: "notebook",
    title: "Разбор",
    language: "python",
    code: "",
    cells: [],
    ...patch,
  };
}

/** Ставит блок на учёт и запоминает все команды, что до него дошли. */
export function standing(snapshot: LabBlockSnapshot, outcome?: LabCommandOutcome): LabCommand[] {
  const seen: LabCommand[] = [];
  const handle: LabBlockHandle = {
    snapshot: () => snapshot,
    execute: async (command) => {
      seen.push(command);
      return outcome ?? { ok: true, note: "сделано" };
    },
  };
  registered.push(registerLabBlock(snapshot.id, handle));
  return seen;
}

/** Спрашивающий, который отвечает наперёд заданным и помнит свои вопросы. */
export function reader(...answers: (string | null)[]) {
  const asked: string[] = [];
  const ask = async (question: string, options: readonly string[]) => {
    asked.push(question);
    const next = answers.shift();
    return next === undefined ? options[0] : next;
  };
  return { ask, asked };
}
