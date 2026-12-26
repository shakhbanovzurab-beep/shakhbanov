import { serializeJsonLd } from "@/shared/lib/json-ld";
import { requestNonce } from "@/shared/lib/nonce";

/**
 * Разметка Schema.org одним тегом.
 *
 * Одноразовое число обязательно, хотя браузер такой скрипт не исполняет:
 * политика содержимого проверяет **все** теги script, включая блоки данных.
 * Без числа строгая политика вырезала бы разметку целиком — и поисковик
 * увидел бы страницу без единой сущности.
 *
 * Компонент серверный: он сам достаёт число текущего запроса, и ни одна
 * страница не обязана про него помнить.
 */
export async function JsonLd({ data }: { data: unknown }) {
  const nonce = await requestNonce();
  return (
    <script
      type="application/ld+json"
      nonce={nonce}
      dangerouslySetInnerHTML={{ __html: serializeJsonLd(data) }}
    />
  );
}
