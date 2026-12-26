"use client";

import { useSyncExternalStore } from "react";

import { type TabKey, isTab } from "./tabs";

/**
 * Открытый раздел кабинета: чтение и переключение.
 *
 * Отделено от состава разделов намеренно. Здесь всё, что умеет только
 * браузер — адресная строка, история, подписка на её изменение, — и потому
 * модуль клиентский. Состав и распознавание разделов лежат рядом без
 * директивы: их читает и сервер, разбирая `?tab=`.
 *
 * Источник правды — адрес, а не состояние компонента: иначе после «назад»
 * адрес и содержимое расходятся, и ссылка на раздел перестаёт что-либо
 * значить.
 */

/** Событие смены раздела: адрес меняем сами, значит сами и оповещаем. */
const TAB_EVENT = "shk:account-tab";

/**
 * Открывает раздел, меняя адрес без полной навигации.
 *
 * История настоящая: `?tab=` попадает в адресную строку, ссылку на раздел
 * можно скопировать и открыть, а кнопка «назад» возвращает туда, откуда
 * пришли. Полная навигация Next.js на её месте перерисовывала бы кабинет
 * целиком на каждое переключение вкладки.
 */
export function openTab(tab: TabKey): void {
  const url = new URL(window.location.href);
  url.searchParams.set("tab", tab);
  window.history.pushState(null, "", url);
  window.dispatchEvent(new Event(TAB_EVENT));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  window.addEventListener(TAB_EVENT, onChange);
  return () => {
    window.removeEventListener("popstate", onChange);
    window.removeEventListener(TAB_EVENT, onChange);
  };
}

function readTab(): TabKey {
  const value = new URL(window.location.href).searchParams.get("tab");
  return isTab(value) ? value : "profile";
}

/**
 * Какой раздел открыт сейчас.
 *
 * На сервере адрес читает страница и передаёт сюда разобранное значение — так
 * первый кадр совпадает с тем, что нарисует браузер.
 */
export function useActiveTab(initial: TabKey): TabKey {
  return useSyncExternalStore(subscribe, readTab, () => initial);
}
