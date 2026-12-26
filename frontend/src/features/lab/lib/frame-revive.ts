/**
 * Часть скрипта документа фрейма, которая показывает разметку, присланную
 * ядром: переносит узлы и заново исполняет их скрипты по порядку.
 *
 * Строка вставляется в `FRAME_DOCUMENT` как есть и живёт в общем замыкании
 * его скрипта: `host`, `measure` и `fail` объявлены там.
 */
export const REVIVE_SCRIPT = `  // --- Разметка, присланная ядром ------------------------------------------
  //
  // Через innerHTML не работает: браузер не исполняет скрипты, вставленные
  // так, а график plotly — это и есть скрипт. Поэтому узлы переносятся, а
  // теги скриптов пересоздаются и выполняются по очереди: внешний обязан
  // загрузиться раньше, чем встроенный его позовёт.
  function revive(markup) {
    var parsed = new DOMParser().parseFromString(markup, "text/html");

    // Стили и шрифты — как есть. Скрипты вынимаются из разметки: клонированный
    // тег скрипта браузер не исполняет, а график plotly — это и есть скрипт,
    // и лежит он внутри своего же контейнера, а не отдельным узлом.
    parsed.querySelectorAll("style, link").forEach(function (node) {
      document.head.appendChild(node.cloneNode(true));
    });
    var scripts = Array.prototype.slice.call(parsed.querySelectorAll("script"));
    scripts.forEach(function (node) { node.remove(); });
    Array.prototype.slice.call(parsed.body.childNodes).forEach(function (node) {
      host.appendChild(node.cloneNode(true));
    });

    // По одному и по порядку: встроенный скрипт зовёт библиотеку, которую
    // загружает предыдущий, и запускать их разом значило бы «Plotly is not
    // defined» через раз.
    function next(index) {
      if (index >= scripts.length) { measure(); setTimeout(measure, 500); return; }
      var original = scripts[index];
      var script = document.createElement("script");
      Array.prototype.slice.call(original.attributes).forEach(function (attribute) {
        script.setAttribute(attribute.name, attribute.value);
      });
      script.textContent = original.textContent;
      if (original.src) {
        script.onload = function () { next(index + 1); };
        script.onerror = function () { next(index + 1); };
        document.head.appendChild(script);
      } else {
        document.body.appendChild(script);
        next(index + 1);
      }
    }
    next(0);
  }
`;
