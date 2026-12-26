import type { ProductAdmin } from "@/features/payments/admin/queries";
import type { ProductKind } from "@/features/payments/types";

/**
 * Черновик формы товара.
 *
 * Цена здесь — рубли строкой: так её вводит человек («490» или «490,50»), а
 * копейки — забота отправки. Статьи — адреса через запятую или с новой
 * строки: товар обычно висит у одной-двух статей.
 */
export type ProductDraft = {
  slug: string;
  kind: ProductKind;
  title_ru: string;
  title_en: string;
  summary_ru: string;
  summary_en: string;
  price: string;
  posts: string;
};

export function blankProduct(): ProductDraft {
  return {
    slug: "",
    kind: "source_code",
    title_ru: "",
    title_en: "",
    summary_ru: "",
    summary_en: "",
    price: "",
    posts: "",
  };
}

export function draftOfProduct(product: ProductAdmin): ProductDraft {
  return {
    slug: product.slug,
    kind: product.kind,
    title_ru: product.title_ru,
    title_en: product.title_en ?? "",
    summary_ru: product.summary_ru,
    summary_en: product.summary_en ?? "",
    price: String(product.price / 100).replace(".", ","),
    posts: product.posts.map((post) => post.slug).join(", "),
  };
}

/** Рубли из поля → копейки; не число — null, и форма не уходит. */
export function kopecksOf(price: string): number | null {
  const normalized = price.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null;
  const value = Math.round(Number(normalized) * 100);
  return value > 0 ? value : null;
}

/** Тело запроса товара: пустой перевод — null, а не пустая строка. */
export function productPayload(draft: ProductDraft, price: number) {
  return {
    slug: draft.slug.trim(),
    kind: draft.kind,
    title_ru: draft.title_ru.trim(),
    title_en: draft.title_en.trim() || null,
    summary_ru: draft.summary_ru.trim(),
    summary_en: draft.summary_en.trim() || null,
    price,
  };
}

/** Адреса статей из поля: через запятую, пробел или перевод строки. */
export function postSlugs(posts: string): string[] {
  return posts
    .split(/[\s,]+/)
    .map((slug) => slug.trim().replace(/^\/?blog\//, ""))
    .filter(Boolean);
}
