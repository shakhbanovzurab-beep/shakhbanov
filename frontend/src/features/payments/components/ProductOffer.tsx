import { fetchPostProducts } from "@/features/payments/api/queries";
import { BuyButton } from "@/features/payments/components/BuyButton";
import { CheckIcon, CodeIcon, FileBadge, LockIcon } from "@/features/payments/components/icons";
import { OwnedProvider } from "@/features/payments/components/OwnedProvider";
import { fileFormat, summaryPoints } from "@/features/payments/lib/product-view";
import { fill } from "@/features/payments/lib/money";
import type { ProductCard } from "@/features/payments/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

type ProductOfferProps = { postId: string; postSlug: string; locale: Locale };

const CHIP = "rounded-full bg-[color-mix(in_oklab,var(--color-text)_7%,transparent)] px-3.5 py-1.5 text-[14px]";

/**
 * Материалы к статье: карточка с описанием, ценой и кнопкой «Купить».
 *
 * Серверный компонент: описание и цена — в HTML, как и вся статья (T-20),
 * а кнопка — единственная клиентская часть. Разметки `Product` нет
 * намеренно: блог не магазин, и стратегия (§8, §22.1) не ставит на товарную
 * выдачу. Ничего не продаётся — блока нет вовсе, без пустого заголовка.
 */
export async function ProductOffer({ postId, postSlug, locale }: ProductOfferProps) {
  const products = await fetchPostProducts(postId, locale);
  if (products.length === 0) return null;
  const t = getDictionary(locale);

  return (
    // `art-plain`: карточка — интерфейс, а не текст статьи, и типографику
    // `.art-body` (отступы абзацев, маркеры списков, цвет ссылок) не наследует.
    <section aria-labelledby="product-offer" className="art-plain mt-12">
      <h2 id="product-offer" className="sr-only">
        {t.productHeading}
      </h2>
      <OwnedProvider ids={products.map((product) => product.id)}>
        <ul className="m-0 flex list-none flex-col gap-5 p-0">
          {products.map((product) => (
            <OfferCard key={product.id} product={product} postSlug={postSlug} locale={locale} />
          ))}
        </ul>
      </OwnedProvider>
    </section>
  );
}

function OfferCard({ product, postSlug, locale }: { product: ProductCard; postSlug: string; locale: Locale }) {
  const t = getDictionary(locale);
  const format = fileFormat(product.file_name);
  const points = summaryPoints(product.summary);
  let formatChip: string | null = null;
  if (format) formatChip = fill(format.archive ? t.productArchive : t.productFileFormat, { ext: format.label });

  return (
    <li className="rounded-[32px] border border-[var(--color-divider)] bg-[var(--color-surface)] p-9 shadow-[0_24px_60px_-32px_rgb(0_0_0/0.28)] @max-[760px]/app:p-6">
      <div className="mb-5 flex flex-wrap items-center gap-2.5">
        <span className="mr-1 inline-flex items-center gap-2 text-[14px] tracking-[0.14em] uppercase opacity-70">
          <CodeIcon />
          {t[`kind_${product.kind}`]}
        </span>
        <span className={CHIP}>{t.productDigital}</span>
        {formatChip ? <span className={CHIP}>{formatChip}</span> : null}
      </div>
      <h3 className="m-0 mb-6 font-[family-name:var(--font-heading)] text-[clamp(24px,4cqw,32px)] leading-[1.2] tracking-[-0.02em]">
        {product.title}
      </h3>
      <div className="grid gap-8 @min-[640px]/app:grid-cols-[1fr_auto]">
        {points.length > 1 ? (
          <ul className="m-0 flex list-none flex-col gap-4 p-0">
            {points.map((point) => (
              <li key={point} className="flex items-start gap-3 text-[17px] leading-[1.55]">
                <CheckIcon className="mt-1 size-[18px] flex-none opacity-70" />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="m-0 text-[17px] leading-[1.6] opacity-85">{product.summary}</p>
        )}
        <div className="flex flex-col items-center gap-4 border-[var(--color-divider)] text-center @min-[640px]/app:w-[260px] @min-[640px]/app:border-l @min-[640px]/app:pl-8">
          {format ? <FileBadge label={format.label} /> : null}
          {product.file_name ? (
            <div className="font-mono text-[15px] break-all opacity-80" translate="no">
              {product.file_name}
            </div>
          ) : null}
          <BuyButton productId={product.id} price={product.price} postSlug={postSlug} locale={locale} />
          <div className="flex items-start gap-2 text-left text-[13px] leading-[1.45] opacity-75">
            <LockIcon className="mt-0.5 size-4 flex-none" />
            {t.productAccess}
          </div>
        </div>
      </div>
    </li>
  );
}
