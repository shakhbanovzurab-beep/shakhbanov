import Link from "next/link";

import { fetchDashboard } from "@/features/admin/api/queries";
import { ViewsChart } from "@/features/admin/components/ViewsChart";
import { resolveLocale } from "@/shared/lib/locale";
import { formatNumber } from "@/shared/lib/format";

const TREND_COLOR = {
  up: "text-[var(--color-accent-2-700)]",
  down: "text-[var(--color-accent-700)]",
  flat: "opacity-60",
} as const;

const ADMIN_BASE = (process.env.ADMIN_PATH ?? "/admin").trim();

export default async function AdminDashboardPage() {
  const [dashboard, locale] = await Promise.all([fetchDashboard(), resolveLocale()]);

  return (
    <>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {dashboard.kpis.map((kpi) => (
          <div key={kpi.key} className="rounded-2xl border border-[var(--color-divider)] p-5">
            <p className="mb-2 text-[12px] font-bold tracking-[0.12em] uppercase opacity-64">
              {kpi.label}
            </p>
            <p className="font-[family-name:var(--font-heading)] text-[26px] leading-none font-bold">
              {kpi.value}
            </p>
            <p className="mt-2 text-[14px]">
              <span className={TREND_COLOR[kpi.trend]}>{kpi.delta}</span>
              <span className="ml-2 opacity-60">{kpi.note}</span>
            </p>
          </div>
        ))}
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <ViewsChart points={dashboard.chart} label="Просмотры по дням" />

        <div className="space-y-4">
          <div className="rounded-2xl border border-[var(--color-divider)] p-5">
            <h2 className="mb-4 text-[16px] font-bold">Требует внимания</h2>
            <ul className="space-y-3">
              {dashboard.queue.map((item) => (
                <li key={item.route}>
                  <Link href={`${ADMIN_BASE}/${item.route}`} className="flex items-start gap-3 text-[16px]">
                    <span
                      aria-hidden
                      className={`mt-1.5 size-2 shrink-0 rounded-full ${
                        item.is_urgent ? "bg-[var(--color-accent)]" : "bg-[var(--color-accent-2-600)]"
                      }`}
                    />
                    <span className="flex-1">{item.text}</span>
                    <span className="text-[14px] opacity-55">{item.meta}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-2xl border border-[var(--color-divider)] p-5">
            <h2 className="mb-4 text-[16px] font-bold">Здоровье системы</h2>
            <ul className="space-y-3">
              {dashboard.health.map((metric) => (
                <li key={metric.label}>
                  <div className="mb-1 flex justify-between text-[14px]">
                    <span className="opacity-74">{metric.label}</span>
                    <span className="font-mono font-bold">{metric.value}</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[var(--color-surface)]">
                    <div
                      className="h-full rounded-full bg-[var(--color-accent-2-600)]"
                      style={{ width: `${Math.round(metric.ratio * 100)}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <section className="mt-6 overflow-hidden rounded-2xl border border-[var(--color-divider)]">
        <h2 className="bg-[var(--color-surface)] px-5 py-3 text-[12px] font-bold tracking-[0.1em] uppercase opacity-70">
          Читают чаще всего
        </h2>
        <ul>
          {dashboard.top_posts.map((post) => (
            <li
              key={post.slug}
              className="flex items-center gap-4 border-t border-[var(--color-divider)] px-5 py-3 text-[16px]"
            >
              <span className="font-mono text-[14px] opacity-55">
                {String(post.position).padStart(2, "0")}
              </span>
              <Link href={`/blog/${post.slug}`} className="min-w-0 flex-1 truncate">
                {post.title}
              </Link>
              <span className="font-mono text-[14px]">{formatNumber(post.views, locale)}</span>
              <span className="w-14 text-right font-mono text-[14px] opacity-70">
                {Math.round(post.completion_rate * 100)}%
              </span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
