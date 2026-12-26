import {
  fetchQuality,
  fetchRankingConfig,
  fetchSurfaces,
} from "@/features/admin/api/queries";
import { RankingWeights } from "@/features/admin/components/RankingWeights";

const SURFACE_LABELS: Record<string, string> = {
  home_carousel: "Главная — карусель",
  article_footer: "Конец статьи",
  sidebar: "Правая колонка",
  search_idle: "Поиск — до запроса",
  empty_results: "Пустая выдача",
};

export default async function AdminRecsysPage() {
  // Три независимых запроса — параллельно.
  const [config, quality, surfaces] = await Promise.all([
    fetchRankingConfig(),
    fetchQuality(),
    fetchSurfaces(),
  ]);

  const metrics = [
    { label: "CTR@4", value: `${(quality.ctr_at_4 * 100).toFixed(1)}%` },
    {
      label: "Дочитываемость перехода",
      value: `${(quality.transition_completion_rate * 100).toFixed(1)}%`,
    },
    { label: "Покрытие каталога", value: `${(quality.catalog_coverage * 100).toFixed(0)}%` },
    { label: "Доля повторов", value: `${(quality.repeat_rate * 100).toFixed(1)}%` },
  ];

  return (
    <>

      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <RankingWeights config={config} />

        <div className="space-y-4">
          <div className="rounded-2xl border border-[var(--color-divider)] p-5">
            <h2 className="mb-4 text-[16px] font-bold">Качество выдачи</h2>
            <dl className="space-y-3">
              {metrics.map((metric) => (
                <div key={metric.label} className="flex items-baseline justify-between gap-3">
                  <dt className="text-[14px] opacity-80">{metric.label}</dt>
                  <dd className="font-mono text-[16px] font-bold">{metric.value}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="rounded-2xl border border-[var(--color-divider)] p-5">
            <h2 className="mb-3 text-[16px] font-bold">Поверхности</h2>
            <ul className="divide-y divide-[var(--color-divider)]">
              {surfaces.map((surface) => (
                <li key={surface.surface} className="flex items-center gap-3 py-3">
                  <span className="flex-1 text-[14px]">
                    {SURFACE_LABELS[surface.surface] ?? surface.surface}
                  </span>
                  <span className="font-mono text-[12px] opacity-70">
                    CTR {(surface.ctr_7d * 100).toFixed(1)}%
                  </span>
                  <span
                    className={`size-2 rounded-full ${
                      surface.is_enabled ? "bg-[var(--color-accent-2-600)]" : "bg-[var(--color-divider)]"
                    }`}
                    title={surface.is_enabled ? "включена" : "выключена"}
                  />
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </>
  );
}
