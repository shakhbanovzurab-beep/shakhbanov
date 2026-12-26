/** Словарь интерфейса, раздел: заметки и избранное. */

export const ru = {
  notes: "Заметки",
  notesHint: "Выделите текст в статье, чтобы добавить",
  notesEmptyTitle: "Заметок пока нет",
  notesEmptyLead:
    "Выделите фрагмент в статье и выберите «Сохранить в заметки» — он появится здесь.",

  // --- Заметки ---
  searchNotes: "Поиск по заметкам",
  noteComment: "Приписка к заметке",
  noteCommentPlaceholder: "Зачем сохранили этот фрагмент?",
  noteAddComment: "Добавить приписку",
  noteEditComment: "Изменить приписку",
  notePostGone: "материал недоступен",
  notesDeleted: "Заметки удалены",
  noteSaved: "Фрагмент сохранён в заметки",
  noteDuplicate: "Этот фрагмент уже в заметках",
  noteFailed: "Не удалось сохранить фрагмент",

  // --- Избранное ---
  savedBtn: "Сохранено",
  favAdded: "сохранено",
  favRemove: "Убрать из избранного",
  favRemoved: "Убрано из избранного",
  favGuest: "Войдите, чтобы сохранять материалы",
  favFailed: "Не удалось сохранить — попробуйте ещё раз",
  favGoneTitle: "Материал недоступен",
  favGoneLead: "Его сняли с публикации. Запись можно убрать.",
} as const;

export const en: Record<keyof typeof ru, string> = {
  notes: "Notes",
  notesHint: "Select text in a post to add one",
  notesEmptyTitle: "No notes yet",
  notesEmptyLead:
    "Select a fragment in a post and choose “Save to notes” — it will appear here.",

  // --- Notes ---
  searchNotes: "Search your notes",
  noteComment: "Your remark",
  noteCommentPlaceholder: "Why did you save this fragment?",
  noteAddComment: "Add a remark",
  noteEditComment: "Edit the remark",
  notePostGone: "post unavailable",
  notesDeleted: "Notes deleted",
  noteSaved: "The fragment is saved to your notes",
  noteDuplicate: "This fragment is already in your notes",
  noteFailed: "Could not save the fragment",

  // --- Saved ---
  savedBtn: "Saved",
  favAdded: "saved",
  favRemove: "Remove from saved",
  favRemoved: "Removed from saved",
  favGuest: "Sign in to save posts",
  favFailed: "Could not save — try again",
  favGoneTitle: "Post unavailable",
  favGoneLead: "It was unpublished. You can remove the entry.",
};
