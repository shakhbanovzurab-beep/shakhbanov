import { ImageResponse } from "next/og";

import { fetchPost } from "@/features/posts/api/queries";
import { OgCard } from "@/shared/og/card";
import { OG_SIZE, ogFont } from "@/shared/og/font";
import { isCanonicalSlug } from "@/shared/lib/slug";

/**
 * Социальная карточка материала.
 *
 * Ключ — слаг, а не произвольный текст в query: иначе адрес превратился бы в
 * открытый генератор картинок с чужой надписью на фоне бренда.
 *
 * Карточка английской версии живёт по `/en/og/<английский слаг>`: прокси
 * переписывает адрес сюда с языком в заголовке, и `fetchPost` ищет слаг среди
 * версий этого языка. Версии на чужом языке он не отдаёт — тогда на карточке
 * имя сайта, а не заголовок на другом языке.
 */
export const revalidate = 86400;

export async function GET(_request: Request, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;
  const post = isCanonicalSlug(slug) ? await fetchPost(slug) : null;

  return new ImageResponse(
    <OgCard title={post?.title ?? "shakhbanov.org"} kicker={post?.category?.name} />,
    { ...OG_SIZE, fonts: [{ name: "DejaVu", data: await ogFont(), style: "normal", weight: 700 }] },
  );
}
