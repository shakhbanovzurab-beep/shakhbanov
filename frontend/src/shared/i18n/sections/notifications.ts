/** Словарь интерфейса, раздел: уведомления. */

export const ru = {
  unread: "непрочитанных",
  notifications: "Уведомления",
  markAllRead: "Отметить всё прочитанным",

  // --- Уведомления ---
  notifEmptyTitle: "Пока тихо",
  notifEmptyLead: "Здесь появятся ответы на ваши комментарии, оценки и новости аккаунта.",
  notifAllReadTitle: "Всё прочитано",
  notifAllReadLead: "Непрочитанных уведомлений нет.",
  notifOpen: "Перейти к обсуждению",
  notifMarkRead: "Прочитано",
  notifClearRead: "Очистить прочитанные",
  notifCleared: "Прочитанные уведомления убраны",
} as const;

export const en: Record<keyof typeof ru, string> = {
  unread: "unread",
  notifications: "Notifications",
  markAllRead: "Mark all as read",

  // --- Notifications ---
  notifEmptyTitle: "All quiet",
  notifEmptyLead: "Replies to your comments, votes and account news will show up here.",
  notifAllReadTitle: "Everything is read",
  notifAllReadLead: "No unread notifications.",
  notifOpen: "Open the thread",
  notifMarkRead: "Mark read",
  notifClearRead: "Clear the read ones",
  notifCleared: "Read notifications removed",
};
