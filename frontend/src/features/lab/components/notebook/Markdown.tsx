"use client";

import Image from "next/image";
import type { ReactNode } from "react";

import { InlineMarkdown } from "@/features/leo/components/blocks/InlineMarkdown";
import { keyed } from "@/features/leo/lib/keyed";

import { highlight } from "../../lib/highlight";
import { type Chunk, parse } from "../../lib/notebook-markdown";
import type { LabLanguage } from "../../types";

/**
 * Markdown текстовой ячейки.
 *
 * Набор блоков тот же, что понимает текстовая ячейка Colab: заголовки, списки
 * (в том числе вложенные), цитаты, таблицы, разделители, картинки, код в
 * тройных кавычках и формулы. Строчная разметка — акценты, ссылки, `код` и
 * TeX — уже разбирается `InlineMarkdown` в ответах Leo, и второй её
 * реализации здесь быть не должно.
 *
 * Разбор идёт в элементы React, а не в HTML-строку: текст ячейки пишет
 * читатель, и путь через `dangerouslySetInnerHTML` означал бы XSS на первой
 * же вставленной картинке с `onerror`.
 */

/**
 * Картинка из заметки.
 *
 * Адрес пишет читатель, и ведёт он на произвольный домен, которого нет в
 * списке разрешённых источников. Поэтому оптимизация выключена: в этом режиме
 * `next/image` отдаёт картинку как есть, не отправляя её в свой обработчик, —
 * и при этом сохраняет ленивую загрузку и место под изображение, чтобы текст
 * заметки не прыгал при подгрузке.
 *
 * Размеры — только пропорция-заглушка: настоящие берёт браузер, а ширину
 * ограничивает стиль ячейки.
 */
function RemoteImage({ src, alt }: { src: string; alt: string }) {
  return (
    <Image
      src={src}
      alt={alt}
      width={960}
      height={540}
      unoptimized
      style={{ width: "100%", height: "auto" }}
    />
  );
}

/** Подсвеченный код в тройных кавычках. Языки — те же три, что и в блоках. */
function CodeChunk({ language, source }: { language: string; source: string }) {
  const lang: LabLanguage = language === "sql" ? "sql" : "python";
  const lines = highlight(source, lang);

  return (
    <pre>
      <code className="lab-code">
        {keyed(lines, (line) => line.map(([, part]) => part).join("")).map(
          ({ key, item }, index) => (
            <span key={key}>
              {keyed(item, ([cls, part]) => cls + part).map(({ key: token, item: [cls, part] }) =>
                cls === "" ? part : (
                  <span key={token} className={cls}>
                    {part}
                  </span>
                ),
              )}
              {index < lines.length - 1 ? "\n" : null}
            </span>
          ),
        )}
      </code>
    </pre>
  );
}

/** Пункты списка с одним уровнем вложенности. */
function ListChunk({ chunk }: { chunk: Extract<Chunk, { kind: "list" }> }) {
  const Tag = chunk.ordered ? "ol" : "ul";
  return (
    <Tag>
      {keyed(chunk.items, (item) => item.text).map(({ key, item }) => (
        <li key={key} style={item.depth > 0 ? { marginLeft: `${item.depth * 1.2}em` } : undefined}>
          <InlineMarkdown text={item.text} />
        </li>
      ))}
    </Tag>
  );
}

function Chunks({ chunks }: { chunks: Chunk[] }): ReactNode {
  return keyed(chunks, (chunk) =>
    chunk.kind === "rule" ? "rule" : chunk.kind === "table" ? chunk.head.join("|") : `${chunk.kind}:${"text" in chunk ? chunk.text : chunk.kind === "code" ? chunk.source : chunk.kind === "image" ? chunk.src : chunk.items[0].text}`,
  ).map(({ key, item }) => {
    switch (item.kind) {
      case "heading": {
        const Tag = `h${item.level}` as "h1" | "h2" | "h3" | "h4";
        return (
          <Tag key={key}>
            <InlineMarkdown text={item.text} />
          </Tag>
        );
      }
      case "paragraph":
        return (
          <p key={key}>
            <InlineMarkdown text={item.text} />
          </p>
        );
      case "quote":
        return (
          <blockquote key={key}>
            <InlineMarkdown text={item.text} />
          </blockquote>
        );
      case "code":
        return <CodeChunk key={key} language={item.language} source={item.source} />;
      case "list":
        return <ListChunk key={key} chunk={item} />;
      case "rule":
        return <hr key={key} />;
      case "image":
        return <RemoteImage key={key} src={item.src} alt={item.alt} />;
      case "table":
        return (
          <div key={key} className="overflow-x-auto">
            <table>
              <thead>
                <tr>
                  {item.head.map((cell) => (
                    <th key={cell} scope="col">
                      <InlineMarkdown text={cell} />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {keyed(item.rows, (row) => row.join("|")).map(({ key: rowKey, item: row }) => (
                  <tr key={rowKey}>
                    {keyed(row, (cell) => cell).map(({ key: cellKey, item: cell }) => (
                      <td key={cellKey}>
                        <InlineMarkdown text={cell} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      default:
        return null;
    }
  });
}

export function Markdown({ source }: { source: string }) {
  return (
    <div className="lab-md">
      <Chunks chunks={parse(source)} />
    </div>
  );
}
