/**
 * Разрезание тела статьи на куски HTML и места вставки виджетов.
 *
 * Интерактив в старом блоге жил прямо в теле материала — разметка, стили и
 * скрипт рядом с текстом. Здесь так нельзя: тело вставляется через
 * `innerHTML`, а он не исполняет `<script>`, и чужие стили с собственными
 * палитрами дрались бы с темой сайта. Поэтому бэкенд оставляет на месте
 * виджета пустой якорь с именем и параметрами, а разметку рисует React.
 */

type Anchored = {
  /** Смещение куска в исходном HTML: устойчивый ключ списка без индекса. */
  readonly key: string;
};

export type ArticleSegment = Anchored &
  (
    | { readonly kind: "html"; readonly html: string }
    | { readonly kind: "widget"; readonly name: string; readonly props: Record<string, unknown> }
  );

// Якорь всегда пустой: содержимое директивы бэкенд внутрь не кладёт.
const WIDGET_RE =
  /<div class="art-widget" data-widget="([^"]+)" data-props="([^"]*)">\s*<\/div>/g;

const ENTITIES: Record<string, string> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
};

const ENTITY_RE = /&(?:amp|lt|gt|quot);/g;

function readProps(raw: string): Record<string, unknown> {
  try {
    const parsed: unknown = JSON.parse(raw.replace(ENTITY_RE, (e) => ENTITIES[e] ?? e));
    return typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : {};
  } catch {
    return {};
  }
}

/**
 * Возвращает чередование кусков разметки и виджетов между ними.
 *
 * Пустые куски HTML отбрасываются: два виджета подряд иначе дали бы между
 * собой пустой `<div>`, который в вертикальном ритме статьи виден отступом.
 */
export function splitArticleSegments(html: string): ArticleSegment[] {
  const segments: ArticleSegment[] = [];
  let cursor = 0;

  WIDGET_RE.lastIndex = 0;
  for (let match = WIDGET_RE.exec(html); match !== null; match = WIDGET_RE.exec(html)) {
    const before = html.slice(cursor, match.index);
    if (before.trim() !== "") {
      segments.push({ key: `html-${cursor}`, kind: "html", html: before });
    }
    segments.push({
      key: `widget-${match.index}`,
      kind: "widget",
      name: match[1],
      props: readProps(match[2]),
    });
    cursor = match.index + match[0].length;
  }

  const tail = html.slice(cursor);
  if (tail.trim() !== "") segments.push({ key: `html-${cursor}`, kind: "html", html: tail });
  return segments;
}
