import Link from "next/link";

import type { QuoteBlock } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";

import { InlineMarkdown } from "./InlineMarkdown";

/**
 * Цитата из материала блога.
 *
 * Отбивается слева полосой акцентного цвета — тем же приёмом, что и цитаты
 * в статьях. Подпись становится ссылкой, когда известен слаг: цитату должно
 * быть на что проверить, иначе она ничем не отличается от пересказа.
 */
export function QuoteBlockView({ block, locale }: { block: QuoteBlock; locale: Locale }) {
  return (
    <figure className="rounded-[6px_16px_16px_6px] border-l-[3px] border-[var(--color-accent)] bg-[var(--color-surface)] px-4 py-3.5">
      <blockquote className="text-[14.5px] leading-[1.6] break-words italic">
        <InlineMarkdown text={block.text} />
      </blockquote>

      {block.author ? (
        <figcaption className="mt-2.5 text-[12px] not-italic opacity-64">
          {block.source ? (
            <Link
              href={localizedPath(`/blog/${block.source}`, locale)}
              className="underline decoration-from-font underline-offset-2 hover:opacity-100"
            >
              {block.author}
            </Link>
          ) : (
            block.author
          )}
        </figcaption>
      ) : null}
    </figure>
  );
}
