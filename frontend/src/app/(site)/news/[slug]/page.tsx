import { type ArticleParams, articleRouteMetadata } from "../../blog/[slug]/article-metadata";
import { ArticleRoute } from "../../blog/[slug]/article-route";

// Новость — та же страница материала, что и статья, только в своём разделе
// (D-09, N-01). Почему без пререндера — см. `blog/[slug]/page.tsx`.
export const revalidate = 300;

export const generateMetadata = articleRouteMetadata;

export default function NewsPage({ params }: ArticleParams) {
  return <ArticleRoute params={params} section="news" />;
}
