/**
 * Страница-песочница для вывода, который рисует себя сам.
 *
 * Сюда попадают две вещи: интерактивные графики (plotly, bokeh, `Styler`) и
 * виджеты ipywidgets. Общее у них то, что разметку и поведение задаёт код
 * читателя, а рисует их чужая библиотека с CDN. На странице сайта ни того ни
 * другого быть не может: разметка недоверенная, а политика содержимого сайта
 * запрещает сторонние скрипты — и правильно делает.
 *
 * Поэтому здесь отдельный документ, отдающийся по своему адресу и со своей
 * политикой. Она разрешает ровно три источника кода — те, с которых грузятся
 * plotly, bokeh и менеджер виджетов, — и запрещает всё остальное: обращения
 * к нашему API, формы, сторонние картинки. Фрейм открывается без
 * `allow-same-origin`, то есть с непрозрачным происхождением: до cookie,
 * хранилища и DOM страницы отсюда не дотянуться.
 *
 * Библиотеки грузятся по надобности: страница с одним графиком не тянет три
 * мегабайта менеджера виджетов, и наоборот.
 */

import { REVIVE_SCRIPT } from "./frame-revive";
import { WIDGETS_SCRIPT } from "./frame-widgets";

/** Адрес документа. Он же — источник фреймов вывода. */
export const FRAME_PATH = "/lab/frame";

/** Версии закреплены: обновление библиотеки не должно приезжать само собой. */
const REQUIRE_JS = "https://cdn.jsdelivr.net/npm/requirejs@2.3.7/require.js";
const MANAGER_JS =
  "https://cdn.jsdelivr.net/npm/@jupyter-widgets/html-manager@1.0.14/dist/embed-amd.js";
const WIDGETS_CSS =
  "https://cdn.jsdelivr.net/npm/@jupyter-widgets/controls@5.0.11/css/widgets.built.css";

/** Источники, с которых рисующим себя библиотекам разрешено грузиться. */
const SOURCES = [
  "https://cdn.jsdelivr.net",
  "https://cdn.plot.ly",
  "https://cdn.bokeh.org",
].join(" ");

/**
 * Политика содержимого фрейма.
 *
 * `unsafe-inline` для скриптов здесь неизбежен: встроенный скрипт — это и
 * есть график, присланный ядром. Опасным это не делает — у документа
 * непрозрачное происхождение, своих данных у него нет, до чужих не достать, а
 * `default-src 'none'` закрывает и обращения к сети, и формы, и всё прочее.
 */
export const FRAME_POLICY = [
  "default-src 'none'",
  `script-src 'unsafe-inline' 'unsafe-eval' ${SOURCES}`,
  `style-src 'unsafe-inline' ${SOURCES}`,
  `img-src data: blob: ${SOURCES}`,
  `font-src data: ${SOURCES}`,
  `connect-src ${SOURCES}`,
  "frame-ancestors 'self'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

/**
 * Разметка документа.
 *
 * Отдаётся маршрутом `/lab/frame`, поэтому строкой: она одна на все фреймы
 * вывода и не зависит ни от чего, что известно на сервере.
 */
export const FRAME_DOCUMENT = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Вывод лаборатории</title>
<style>
  html, body { margin: 0; padding: 0; background: transparent; overflow-x: auto; }
  #host { min-height: 20px; }
  /* График просит «сто процентов» высоты родителя, а родителя по высоте нет:
     в ноутбуке её задаёт ячейка, а не документ, и проценты обращаются в ноль.
     Явная высота здесь — единственный способ показать график, а не пустоту.
     Через !important, потому что проценты стоят прямо в теге. */
  .plotly-graph-div { height: 420px !important; }
  body { font: 14px system-ui, sans-serif; }
  .fail { color: #b00020; padding: 6px 0; }
</style>
</head>
<body>
<div id="host"></div>
<script>
(function () {
  var host = document.getElementById("host");
  var manager = null;
  var comms = {};
  var waiting = [];
  var shown = {};
  var last = 0;
  var loading = false;

  function tell(message) { parent.postMessage(message, "*"); }

  function measure() {
    // Берётся наибольшее из трёх: корень документа, тело и сам блок вывода.
    // Одного мало — bokeh рисует себя в теневом дереве, и высота корня
    // остаётся прежней, хотя содержимое давно выросло.
    var height = Math.ceil(Math.max(
      document.documentElement.scrollHeight,
      document.body.scrollHeight,
      host.scrollHeight,
      host.getBoundingClientRect().height
    ));
    if (height === last) return;
    last = height;
    tell({ kind: "lab-frame-height", height: height });
  }

  function fail(text) {
    host.innerHTML = '<p class="fail">' + text + "</p>";
    measure();
  }

${REVIVE_SCRIPT}
${WIDGETS_SCRIPT}
  window.addEventListener("message", function (event) {
    var data = event.data;
    if (!data || typeof data !== "object") return;
    if (data.kind === "lab-frame-html") { revive(data.html || ""); return; }
    if (data.kind === "lab-widget-feed") bootWidgets(data);
  });

  // Высота меряется не один раз, а некоторое время. Библиотеки рисуют себя
  // асинхронно и по-разному: plotly считает раскладку после загрузки, bokeh
  // рисует в теневом дереве, чей рост наблюдатель размера не замечает.
  // Первые десять секунд опрашиваем, дальше — только по событию.
  if (window.ResizeObserver) {
    var watcher = new ResizeObserver(measure);
    watcher.observe(document.documentElement);
    watcher.observe(document.body);
  }
  var ticks = 0;
  var timer = setInterval(function () {
    measure();
    ticks += 1;
    if (ticks > 20) clearInterval(timer);
  }, 500);

  tell({ kind: "lab-frame-ready" });
})();
</script>
</body>
</html>`
  .replace("WIDGETS_CSS_URL", WIDGETS_CSS)
  .replace("REQUIRE_JS_URL", REQUIRE_JS)
  .replace("MANAGER_JS_URL", MANAGER_JS);
