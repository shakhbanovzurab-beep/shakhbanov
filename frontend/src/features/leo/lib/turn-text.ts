import type { LeoTurn } from "@/features/leo/lib/leo-state";

/** Реплики диалога: чья она и что в ней спросили. */

/** Реплика читателя — та, где первый текстовый блок с ролью user. */
export function isUserTurn(turn: LeoTurn): boolean {
  const first = turn.blocks.find((block) => block.type === "text");
  return first?.type === "text" && first.role === "user";
}

/** Текст вопроса, который правится внутри того же бабла. */
export function userText(turn: LeoTurn): string {
  const block = turn.blocks.find((item) => item.type === "text");
  return block?.type === "text" ? block.text : "";
}
