import type { Locale, TocItem } from "@/shared/api/types";

import { withRenderedMath } from "../lib/math";
import { splitArticleSegments } from "../lib/segments";
import { ArticleWidget } from "./ArticleWidget";

/** Общие атрибуты обеих иконок кнопки: контур, без заливки. */
const ICON_ATTRS =
  'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" ' +
  'stroke-linecap="round" stroke-linejoin="round"';

/** Иконка «скопировать» — та же, что в блоках кода Leo. */
const COPY_ICON =
  `<svg aria-hidden="true" class="codeblk-icon-copy" ${ICON_ATTRS}>` +
  '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="3.4" />' +
  '<path d="M15.5 5.2A2.6 2.6 0 0 0 13.4 4H7.4A3.4 3.4 0 0 0 4 7.4v6a2.6 2.6 0 0 0 1.2 2.1" />' +
  "</svg>";

/** Свернуть: стрелки сходятся к середине. */
const FOLD_ICON =
  `<svg aria-hidden="true" class="codeblk-icon-fold" ${ICON_ATTRS}>` +
  '<polyline points="7 5 12 10 17 5" />' +
  '<polyline points="7 19 12 14 17 19" />' +
  "</svg>";

/** Развернуть: те же стрелки, но расходятся от середины.
 *
 * Отдельная иконка, а не поворот первой: фигура симметрична относительно
 * центра, и rotate(180deg) её никак не менял. */
const UNFOLD_ICON =
  `<svg aria-hidden="true" class="codeblk-icon-unfold" ${ICON_ATTRS}>` +
  '<polyline points="7 10 12 5 17 10" />' +
  '<polyline points="7 14 12 19 17 14" />' +
  "</svg>";

/** Галочка вместо подписи: подтверждение читается без текста рядом с кнопкой. */
const DONE_ICON =
  `<svg aria-hidden="true" class="codeblk-icon-done" ${ICON_ATTRS}>` +
  '<path d="M5 12.5l4.5 4.5L19 7.5" />' +
  "</svg>";

/** Экранирует подписи перед вставкой в атрибуты собираемой разметки. */
function escapeAttribute(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;");
}

type CodeLabels = {
  copy: string;
  copied: string;
  fold: string;
  unfold: string;
  /** Шаблон со счётчиком: {n} заменяется числом скрытых строк. */
  hidden: string;
};

/**
 * Надстраивает над блоками кода шапку: слева язык, справа кнопка копирования.
 *
 * Бэкенд отдаёт голый <pre class="codeblk" data-lang>, потому что подсветка
 * считается на сервере и не тянет подсветчик в бандл. Кнопку в этот <pre> не
 * положить: по спецификации внутри него только фразовый контент, — поэтому
 * блок оборачивается в <figure>, как это сделано у блоков кода Leo.
 *
 * Блок с запуском сюда не попадает: разбор Markdown отдаёт его якорем
 * виджета, и рисует его React тем же компонентом, что и блоки кода Leo.
 */
function withCodeHeaders(html: string, labels: CodeLabels): string {
  const copy = escapeAttribute(labels.copy);
  const copied = escapeAttribute(labels.copied);
  const fold = escapeAttribute(labels.fold);
  const unfold = escapeAttribute(labels.unfold);

  return html.replace(
    /<pre class="codeblk"(?: data-lang="([^"]*)")?>[\s\S]*?<\/pre>/g,
    (block: string, lang: string | undefined) => {
      // Строки уже размечены построчно, поэтому их достаточно пересчитать.
      const lines = block.match(/class="cl"/g)?.length ?? 0;
      const hidden = escapeAttribute(labels.hidden.replace("{n}", String(lines)));

      return (
        '<figure class="codeblk-fig">' +
        '<figcaption class="codeblk-head">' +
        `<span class="codeblk-lang">${lang ?? ""}</span>` +
        `<span class="codeblk-hidden">${hidden}</span>` +
        '<span class="codeblk-tools">' +
        `<button type="button" class="codeblk-fold" aria-expanded="true" ` +
        `aria-label="${fold}" title="${fold}" data-fold-label="${fold}" ` +
        `data-unfold-label="${unfold}">${FOLD_ICON}${UNFOLD_ICON}</button>` +
        `<button type="button" class="codeblk-copy" aria-label="${copy}" ` +
        `title="${copy}" data-copy-label="${copy}" data-copied-label="${copied}">` +
        `${COPY_ICON}${DONE_ICON}</button>` +
        "</span>" +
        "</figcaption>" +
        block +
        "</figure>"
      );
    },
  );
}

/**
 * Оборачивает таблицы в прокручиваемый контейнер.
 *
 * У таблицы минимальная ширина равна сумме минимумов колонок, и в узкой
 * колонке сетки она растягивает всю страницу. Прототип решает это тем же
 * div с overflow:auto вокруг каждой таблицы.
 */
function withScrollableTables(html: string): string {
  return html
    .replaceAll("<table", '<div class="art-scroll"><table')
    .replaceAll("</table>", "</table></div>");
}

/** Проставляет якоря заголовкам, чтобы оглавление и ссылки работали. */
function withAnchors(html: string, toc: TocItem[]): string {
  if (toc.length === 0) return html;
  let result = html;
  for (const item of toc) {
    const pattern = new RegExp(`<h${item.level}(?![^>]*\\sid=)`, "i");
    result = result.replace(pattern, `<h${item.level} id="${item.anchor}"`);
  }
  return result;
}

type ArticleBodyProps = {
  html: string;
  toc: TocItem[];
  codeLabels: CodeLabels;
  locale: Locale;
};

/**
 * Тело статьи.
 *
 * HTML приходит с бэкенда, где он собран из Markdown автора — не из
 * пользовательского ввода. Ширину колонки и кегль задаёт .art-body на
 * родителе: стили описаны через :where в globals.css, чтобы не тащить
 * дополнительный плагин типографики в бандл.
 *
 * Текст статьи вставляется через innerHTML, а интерактивные блоки —
 * настоящими компонентами между кусками этого текста. Иначе их не оживить:
 * innerHTML не исполняет <script>, и виджет остался бы мёртвой разметкой.
 */
export function ArticleBody({
  html,
  toc,
  codeLabels,
  locale,
}: ArticleBodyProps) {
  const prepared = withCodeHeaders(
    withScrollableTables(withRenderedMath(withAnchors(html, toc))),
    codeLabels,
  );
  const segments = splitArticleSegments(prepared);

  return (
    <div className="art-body">
      {segments.map((segment) =>
        segment.kind === "html" ? (
          <div
            key={segment.key}
            dangerouslySetInnerHTML={{ __html: segment.html }}
          />
        ) : (
          <ArticleWidget
            key={segment.key}
            name={segment.name}
            props={segment.props}
            locale={locale}
          />
        ),
      )}
    </div>
  );
}
