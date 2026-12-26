/** Варианты в списках вкладки настроек: дни недели и часовые пояса. */

/** Дни недели: 0 — понедельник, как в `date.weekday()` на сервере. */
export const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;

/**
 * Часовые пояса, предлагаемые списком.
 *
 * Полный список IANA — это шестьсот строк, из которых читателю нужна одна.
 * Первым пунктом идёт пояс его собственного браузера, и в подавляющем
 * большинстве случаев выбор на этом заканчивается. Сервер принимает любой
 * пояс из базы IANA, так что список — это удобство, а не ограничение.
 */
export const COMMON_ZONES = [
  "Europe/Moscow",
  "Europe/Kaliningrad",
  "Europe/Berlin",
  "Europe/London",
  "Asia/Yekaterinburg",
  "Asia/Novosibirsk",
  "Asia/Almaty",
  "Asia/Tbilisi",
  "Asia/Dubai",
  "Asia/Bangkok",
  "America/New_York",
  "America/Los_Angeles",
  "UTC",
];
