import type { Dictionary } from "@/shared/i18n/dictionary";

import type { ComposerLabels } from "./components/CommentComposer";

/**
 * Подписи редактора комментария из словаря.
 *
 * Редактор один, но ставится в двух местах — под статьёй и на странице
 * обсуждения. Набор подписей у него длинный, и переписывать его в каждом месте
 * значило бы однажды забыть строку в одном из двух и не заметить этого.
 */
export function composerLabels(t: Dictionary): ComposerLabels {
  return {
    writeComment: t.writeComment,
    send: t.send,
    sent: t.cmtSent,
    published: t.cmtPublished,
    sendFailed: t.cmtSendFailed,
    tooLong: t.cmtTooLong,
    charsLeft: t.cmtCharsLeft,
    attach: t.fmtAttach,
    uploadFailed: t.cmtUploadFailed,
    tooManyFiles: t.cmtTooManyFiles,
    removeFile: t.cmtRemoveFile,
    toastClose: t.toastClose,
    format: t.fmtFormat,
    text: t.blockText,
    link: t.fmtLink,
    linkPlace: t.fmtLinkPlace,
    linkApply: t.fmtLinkApply,
    linkCancel: t.fmtLinkCancel,
    bold: t.fmtBold,
    italic: t.fmtItalic,
    formula: t.fmtFormula,
    h1: t.blockH1,
    h2: t.blockH2,
    h3: t.blockH3,
    ol: t.blockOl,
    ul: t.blockUl,
  };
}
