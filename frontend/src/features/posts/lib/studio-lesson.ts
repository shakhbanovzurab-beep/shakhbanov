/**
 * Содержание урока «Понятие вектора»: задания, разборы и реплики студии.
 *
 * Тексты заданий живут здесь, а не в теле статьи, по двум причинам. Директива
 * `::: widget` возит параметры строкой JSON — сложить туда полтора десятка
 * разборов значит потерять и типы, и переносы строк. И главное: правильность
 * ответов проверяется тестами, которые пересчитывают её геометрией из
 * `vectors.ts`, а не сверяются с флажком рядом. Задание с неверным ответом
 * роняет сборку, а не доезжает до читателя.
 */

import type { Block } from "./studio-lesson-model";
import { ZAPIS } from "./studio-blocks/notation";
import { ADRES } from "./studio-blocks/address";
import { RAVENSTVO } from "./studio-blocks/equality";
import { FORMY } from "./studio-blocks/forms";
import { DLINA } from "./studio-blocks/length";
import { RAZMERNOST } from "./studio-blocks/dimension";
import { BOSS } from "./studio-blocks/delivery";

export const BLOCKS: readonly Block[] = [ZAPIS, ADRES, RAVENSTVO, FORMY, DLINA, RAZMERNOST, BOSS];

const BY_ID = new Map(BLOCKS.map((block) => [block.id, block]));

export const blockById = (id: unknown): Block | undefined =>
  typeof id === "string" ? BY_ID.get(id) : undefined;
