import { PostEditor } from "@/features/admin/components/PostEditor";
import { fetchCategories } from "@/features/taxonomy/api/queries";

export const dynamic = "force-dynamic";

/** Черновик по умолчанию — тот же, что в прототипе редактора. */
const DRAFT = `# Сезонность, которой нет

Ложная периодичность в рядах продаж чаще всего объясняется календарём,
а не поведением покупателей.

## Как её ловит STL

STL раскладывает ряд на тренд, сезонность и остаток.
Важно задавать period явно — автоопределение здесь врёт.

\`\`\`python
res = STL(s, period=12, robust=True).fit()
\`\`\`

> Если сезонная компонента меняет амплитуду, переходите к мультипликативной модели.

Дальше — проверка остатков на автокорреляцию.`;

export default async function AdminEditorPage() {
  const categories = await fetchCategories().catch(() => []);
  return <PostEditor categories={categories} initialMarkdown={DRAFT} />;
}
