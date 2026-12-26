import Link from "next/link";

import { fetchAdminPosts, fetchPostCounters } from "@/features/admin/api/queries";
import { formatDate, formatNumber } from "@/shared/lib/format";
import { resolveLocale } from "@/shared/lib/locale";

const STATUS_STYLE: Record<string, string> = {
  published: "bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-900)]",
  draft: "bg-[var(--color-surface)]",
  scheduled: "bg-[var(--color-accent-200)] text-[var(--color-accent-900)]",
  archived: "bg-[var(--color-surface)] opacity-74",
};

const STATUS_LABEL: Record<string, string> = {
  published: "Опубликована",
  draft: "Черновик",
  scheduled: "Запланирована",
  archived: "В архиве",
};

const TABS = [
  { key: undefined, label: "Все", counter: "all" },
  { key: "published", label: "Опубликованы", counter: "published" },
  { key: "draft", label: "Черновики", counter: "draft" },
  { key: "scheduled", label: "Запланированы", counter: "scheduled" },
] as const;

const ADMIN_BASE = (process.env.ADMIN_PATH ?? "/admin").trim();

type SearchParams = Promise<{ status?: string }>;

export default async function AdminPostsPage({ searchParams }: { searchParams: SearchParams }) {
  const [params, locale] = await Promise.all([searchParams, resolveLocale()]);
  const [posts, counters] = await Promise.all([
    fetchAdminPosts(params.status),
    fetchPostCounters(),
  ]);

  return (
    <>

      <div className="mb-6 flex flex-wrap gap-2">
        {TABS.map((tab) => {
          const isActive = params.status === tab.key;
          return (
            <Link
              key={tab.label}
              href={tab.key ? `${ADMIN_BASE}/posts?status=${tab.key}` : `${ADMIN_BASE}/posts`}
              className={`flex items-center gap-2 rounded-full border px-4 py-2 text-[14px] font-bold transition-colors ${
                isActive
                  ? "border-transparent bg-[var(--color-text)] text-[var(--color-bg)]"
                  : "border-[var(--color-divider)] hover:bg-[var(--color-surface)]"
              }`}
            >
              {tab.label}
              <span className="opacity-60">{counters[tab.counter]}</span>
            </Link>
          );
        })}
      </div>

      <div className="overflow-x-auto rounded-2xl border border-[var(--color-divider)]">
        <table className="w-full min-w-[640px] text-[16px]">
          <thead>
            <tr className="bg-[var(--color-surface)] text-[12px] tracking-[0.1em] uppercase opacity-70">
              <th className="px-5 py-3 text-left font-bold">Заголовок</th>
              <th className="px-5 py-3 text-left font-bold">Раздел</th>
              <th className="px-5 py-3 text-left font-bold">Статус</th>
              <th className="px-5 py-3 text-right font-bold">Просмотры</th>
              <th className="px-5 py-3 text-right font-bold">Дата</th>
            </tr>
          </thead>
          <tbody>
            {posts.map((post) => (
              <tr key={post.id} className="border-t border-[var(--color-divider)]">
                <td className="px-5 py-3">
                  <Link href={`/blog/${post.slug}`} className="font-bold hover:opacity-70">
                    {post.title}
                  </Link>
                  <p className="font-mono text-[12px] opacity-55">{post.slug}</p>
                </td>
                <td className="px-5 py-3 text-[14px] opacity-74">{post.category ?? "—"}</td>
                <td className="px-5 py-3">
                  <span
                    className={`rounded-full px-2.5 py-1 text-[12px] font-bold ${
                      STATUS_STYLE[post.status] ?? ""
                    }`}
                  >
                    {STATUS_LABEL[post.status] ?? post.status}
                  </span>
                </td>
                <td className="px-5 py-3 text-right font-mono text-[14px]">
                  {post.views > 0 ? formatNumber(post.views, locale) : "—"}
                </td>
                <td className="px-5 py-3 text-right font-mono text-[14px] opacity-70">
                  {formatDate(post.published_at, locale) || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {posts.length === 0 ? (
        <p className="mt-6 text-center text-[16px] opacity-70">В этой вкладке пока пусто</p>
      ) : null}
    </>
  );
}
