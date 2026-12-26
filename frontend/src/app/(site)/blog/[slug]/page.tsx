import { type ArticleParams, articleRouteMetadata } from "./article-metadata";
import { ArticleRoute } from "./article-route";

export const revalidate = 300;

/*
 * Пререндера здесь нет намеренно, пока на сайте больше одного языка.
 *
 * Раньше маршрут объявлял `generateStaticParams` и становился инкрементально
 * статическим: HTML жил в кэше, а `revalidate` выше им управлял. С включённым
 * английским это перестало работать. `/en/blog/...` прокси переписывает в этот
 * же маршрут, и от русской версии он отличается только заголовком `x-locale`,
 * который читает `resolveLocale()`. Заголовки в статической отрисовке
 * недоступны, поэтому пререндеренная страница падала на `DYNAMIC_SERVER_USAGE`:
 * и статья, и несуществующий адрес отвечали 500 вместо 200 и 404.
 *
 * Даже без падения пререндер был бы неверен: адрес у русской и английской
 * версии после переписывания один, значит в кэш уехал бы один HTML на оба
 * языка. Чтобы вернуть пререндер, локаль должна попасть в адрес отдельным
 * сегментом маршрута, а не в заголовок запроса.
 */

export const generateMetadata = articleRouteMetadata;

export default function ArticlePage({ params }: ArticleParams) {
  return <ArticleRoute params={params} section="blog" />;
}
