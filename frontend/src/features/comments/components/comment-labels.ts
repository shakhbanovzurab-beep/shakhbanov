import type { FormatLabels } from "./format-labels";

/** Подписи ветки обсуждения: голоса, ответ, правка и удаление. */
export type CommentLabels = FormatLabels & {
  charsLeft: string;
  reply: string;
  top: string;
  up: string;
  down: string;
  /** Подсказка гостю: голос привязан к аккаунту. */
  voteGuest: string;
  /** Сообщение, когда сервер голос не принял. */
  voteFailed: string;
  edit: string;
  remove: string;
  removeConfirm: string;
  save: string;
  cancel: string;
};
