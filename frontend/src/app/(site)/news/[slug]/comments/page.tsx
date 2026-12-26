// Обсуждение новости — та же страница, что у статьи: адрес материала она
// берёт из его рубрики, а не из маршрута.
export const dynamic = "force-dynamic";

export { default, generateMetadata } from "../../../blog/[slug]/comments/page";
