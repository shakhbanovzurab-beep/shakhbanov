/**
 * Вставка стороннего скрипта.
 *
 * Скрипт вставляется элементом, созданным уже доверенным кодом страницы:
 * при `'strict-dynamic'` такой скрипт наследует доверие и номера не требует.
 * Повторная вставка того же адреса ничего не делает — счётчик или сеть,
 * загруженные дважды, считали бы каждый показ два раза.
 */
export function injectScript(src: string): void {
  if (document.querySelector(`script[src="${src}"]`)) return;
  const script = document.createElement("script");
  script.src = src;
  script.async = true;
  document.head.append(script);
}
