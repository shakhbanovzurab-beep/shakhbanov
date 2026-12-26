import { ImageResponse } from "next/og";

import type { Locale } from "@/shared/api/types";
import { resolveLocale } from "@/shared/lib/locale";
import { OgCard } from "@/shared/og/card";
import { OG_SIZE, ogFont } from "@/shared/og/font";

/**
 * Социальная карточка сайта по умолчанию.
 *
 * Отдельный маршрут со стабильным адресом, а не файловое соглашение
 * `opengraph-image`: Next подставляет его только там, где страница не
 * объявила `openGraph` сама, а объявляют его почти все — и картинка
 * пропадала. Постоянный адрес можно указать явно из любой страницы.
 */
export const revalidate = 86400;

/**
 * Надпись на карточке — на языке страницы (I-01): английская страница
 * объявляет `/en/og`, прокси переписывает его сюда с языком в заголовке.
 */
const SLOGAN: Record<Locale, string> = {
  ru: "Разборы статей, код и проверка гипотез на своих данных",
  en: "Papers taken apart, code and hypotheses tested on my own data",
};

export async function GET() {
  const locale = await resolveLocale();
  return new ImageResponse(
    <OgCard title={SLOGAN[locale]} />,
    { ...OG_SIZE, fonts: [{ name: "DejaVu", data: await ogFont(), style: "normal", weight: 700 }] },
  );
}
