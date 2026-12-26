"use client";

import type { Theme } from "@/shared/api/account-types";
import { THEME_KEY } from "@/shared/lib/theme-script";

/**
 * Единственный источник правды о теме после гидратации — сам документ.
 *
 * Три места умели переключать тему: кнопка в шапке, командная палитра и
 * настройки аккаунта. Каждое держало своё состояние, и они расходились:
 * переключение из палитры не перерисовывало кнопку в шапке, а тумблер в
 * кабинете не знал ни о том, ни о другом. Здесь состояние одно — атрибут на
 * `<html>`, — а подписка на его изменение общая.
 *
 * Артефактов при переключении нет по построению: меняется атрибут, а вместе с
 * ним весь набор переменных CSS. Ни перезагрузки, ни второй отрисовки, ни
 * вспышки чужого фона между ними.
 */

const MEDIA = "(prefers-color-scheme: dark)";

/** Что показывать при данном предпочтении. */
export function resolveTheme(preference: Theme): "light" | "dark" {
  if (preference !== "system") return preference;
  return window.matchMedia(MEDIA).matches ? "dark" : "light";
}

function isTheme(value: string | null): value is Theme {
  return value === "light" || value === "dark" || value === "system";
}

/** Выбор, сохранённый в браузере; без доступа к хранилищу — «как в системе». */
function storedPreference(): Theme {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return isTheme(value) ? value : "system";
  } catch {
    return "system";
  }
}

/**
 * Что выбрал читатель. Атрибута может не быть (см. `restoreTheme`) — тогда
 * выбор берётся оттуда же, откуда его берёт скрипт в <head>.
 */
export function readPreference(): Theme {
  const value = document.documentElement.getAttribute("data-theme-pref");
  return isTheme(value) ? value : storedPreference();
}

/**
 * Какая тема показывается прямо сейчас. Без атрибута её выбирает правило
 * `:root:not([data-theme="light"])` в globals.css, то есть система, — и
 * тумблер должен показывать то же, что видно на экране, а не «светлую».
 */
export function readTheme(): "light" | "dark" {
  const value = document.documentElement.getAttribute("data-theme");
  if (value === "light" || value === "dark") return value;
  return resolveTheme(readPreference());
}

function paintTheme(preference: Theme): void {
  const root = document.documentElement;
  const theme = resolveTheme(preference);
  root.setAttribute("data-theme", theme);
  root.setAttribute("data-theme-pref", preference);
  root.style.colorScheme = theme;
}

/**
 * Возвращает теме атрибуты, если их сняли.
 *
 * Снимает их сам React: когда гидратация срывается (Safari на iPhone, например,
 * успевает обернуть номер телефона в ссылку), он перерисовывает корень с нуля,
 * забирает <html> себе и удаляет с него все атрибуты, кроме своих. Поставленное
 * скриптом в <head> пропадает: страница тёмная по системе, а тумблер считал её
 * светлой. Выбор читателя при этом цел — он в хранилище.
 */
function restoreTheme(): void {
  if (!document.documentElement.hasAttribute("data-theme")) paintTheme(storedPreference());
}

/**
 * Применяет предпочтение к документу и запоминает его.
 *
 * Запись в localStorage обёрнута: в приватном режиме она бросает исключение,
 * и тема просто не переживёт перезагрузку — это лучше, чем сломанный
 * переключатель.
 */
export function applyTheme(preference: Theme): void {
  paintTheme(preference);
  try {
    localStorage.setItem(THEME_KEY, preference);
  } catch {
    // Приватный режим запрещает запись — тема действует до перезагрузки.
  }
}

/**
 * Подписка на смену темы: и на переключение в интерфейсе, и на смену
 * системной, когда выбрано «как в системе». Заодно держит атрибуты темы на
 * месте, если их снимут (см. `restoreTheme`).
 */
export function subscribeTheme(onChange: () => void): () => void {
  // Подписка случается после первой отрисовки — в том числе после той, что
  // сняла атрибуты, — поэтому восстановление здесь, а не только в наблюдателе.
  restoreTheme();
  const observer = new MutationObserver(() => {
    restoreTheme();
    onChange();
  });
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme", "data-theme-pref"],
  });

  const media = window.matchMedia(MEDIA);
  const follow = () => {
    if (readPreference() === "system") applyTheme("system");
    onChange();
  };
  media.addEventListener("change", follow);

  return () => {
    observer.disconnect();
    media.removeEventListener("change", follow);
  };
}
