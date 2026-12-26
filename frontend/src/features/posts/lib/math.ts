import katex from "katex";

/**
 * Разметка формул в теле статьи.
 *
 * Бэкенд намеренно оставляет формулы неразобранными: markdown-it помечает их
 * `<span class="math inline">` и `<div class="math block">`, а собирает
 * разметку уже здесь. Причина в том, что KaTeX — библиотека для JavaScript, и
 * второй её реализации для Python, дающей ту же вёрстку, нет.
 *
 * Модуль работает на сервере: `ArticleBody` — серверный компонент, страница
 * материала пересобирается раз в пять минут (`revalidate`), и читатель
 * получает готовый HTML. Прежний блог считал формулы в браузере скриптом с
 * CDN — оттуда брались и скачок вёрстки при загрузке, и пустые места вместо
 * формул у поисковых роботов.
 */

// markdown-it экранирует содержимое формулы четырьмя сущностями: KaTeX ждёт
// исходный TeX, поэтому их надо развернуть обратно.
const ENTITIES: Record<string, string> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
};

const ENTITY_RE = /&(?:amp|lt|gt|quot);/g;

// Содержимое формулы экранировано, поэтому закрывающий тег внутри неё
// встретиться не может — разбор одним выражением безопасен.
const MATH_RE = /<(span|div) class="math (inline|block)">([\s\S]*?)<\/\1>/g;

function decodeEntities(value: string): string {
  return value.replace(ENTITY_RE, (entity) => ENTITIES[entity] ?? entity);
}

/**
 * Что автору разрешено просить у KaTeX сверх математики.
 *
 * По умолчанию KaTeX запрещает всё, что порождает произвольную разметку.
 * Здесь разрешены ровно две команды — `\htmlData` и `\htmlClass`, — и ими
 * помечаются части формулы, у которых есть пояснение. Ни `\href`, ни
 * `\includegraphics` в список не входят: они выпускают в текст материала
 * чужой адрес, а текст пишет роль с наименьшим доверием в редакции.
 */
const ALLOWED_COMMANDS = new Set(["\\htmlData", "\\htmlClass"]);

// Пояснение живёт в `data-note`, а показывает его CSS через `content: attr()`.
// Клиентского кода здесь нет вовсе: подсказка к формуле не стоит ни байта
// в бандле и работает до гидратации.
const NOTE_RE = /<span([^>]*\sdata-note="[^"]*")/g;

/**
 * Запятая внутри пояснения.
 *
 * `\htmlData` у KaTeX разбирает своё содержимое как список `ключ=значение`
 * через запятую, поэтому пояснение с запятой он молча выбрасывает целиком —
 * и подсказка пропадает, не сообщив об этом ни автору, ни читателю. Русская
 * фраза без запятых — требование, которого автор не обязан держать в голове,
 * поэтому запятая прячется здесь и возвращается после разбора.
 *
 * Метка печатная, а не управляющий символ: на `\u0001` лексер KaTeX спотыкается
 * и выбрасывает атрибут ровно так же, как на запятой.
 */
const NOTE_BODY_RE = /(\\htmlData\{note=)([^}]*)\}/g;
const COMMA_MARK = "@@COMMA@@";

/**
 * Заменяет пометки формул на разметку KaTeX.
 *
 * `strict: false` и `throwOnError: false` — те же настройки, что в формулах
 * Leo: при неразобранном TeX читатель видит исходную строку, а не пустое
 * место. Выносная формула заворачивается в прокручиваемый блок: длинное
 * выражение шире колонки текста и иначе растягивало бы страницу.
 *
 * Части с пояснением получают `tabindex`: подсказка показывается и по
 * наведению, и по фокусу, иначе она досталась бы только мыши.
 */
export function withRenderedMath(html: string): string {
  return html.replace(MATH_RE, (source, _tag: string, kind: string, body: string) => {
    const display = kind === "block";
    try {
      const tex = decodeEntities(body)
        .trim()
        .replace(NOTE_BODY_RE, (_whole, head: string, note: string) =>
          `${head}${note.replaceAll(",", COMMA_MARK)}}`,
        );
      const rendered = katex
        .renderToString(tex, {
          displayMode: display,
          throwOnError: false,
          strict: false,
          trust: (context) => ALLOWED_COMMANDS.has(context.command),
        })
        .replace(NOTE_RE, '<span$1 tabindex="0" role="note"')
        .replaceAll(COMMA_MARK, ",");
      return display ? `<div class="art-math">${rendered}</div>` : rendered;
    } catch {
      return source;
    }
  });
}
