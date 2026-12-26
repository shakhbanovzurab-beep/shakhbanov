import { fetchAdminProducts } from "@/features/payments/admin/queries";
import { ProductsManager } from "@/features/payments/admin/ProductsManager";

/**
 * Раздел админки «Товары»: цифровые материалы в конце статей.
 *
 * Список приезжает на сервере готовым — как у «Проектов», — а правка
 * живёт в браузере поверх того же списка.
 */
export default async function AdminShopPage() {
  const products = await fetchAdminProducts();
  return <ProductsManager products={products} />;
}
