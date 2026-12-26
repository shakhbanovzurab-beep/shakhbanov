import { fetchLeoUsage } from "@/features/admin/api/queries";

export default async function AdminLeoPage() {
  const usage = await fetchLeoUsage();

  const kpis = [
    { label: "Диалогов за 7 дней", value: String(usage.conversations_7d) },
    { label: "Средняя длина", value: `${usage.average_turns} реплики` },
    { label: "Расход", value: `$${usage.cost_usd_7d.toFixed(2)}` },
    { label: "Жалобы", value: String(usage.complaints_open) },
  ];

  return (
    <>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {kpis.map((kpi) => (
          <div key={kpi.label} className="rounded-2xl border border-[var(--color-divider)] p-5">
            <p className="mb-2 text-[12px] font-bold tracking-[0.12em] uppercase opacity-64">
              {kpi.label}
            </p>
            <p className="font-[family-name:var(--font-heading)] text-[26px] leading-none font-bold">
              {kpi.value}
            </p>
          </div>
        ))}
      </div>

      <div className="mt-6 rounded-2xl border border-[var(--color-divider)] p-5">
        <h2 className="mb-3 text-[16px] font-bold">Ограничения песочницы</h2>
        <dl className="grid gap-3 sm:grid-cols-2">
          {[
            { label: "Шагов инструментов за ответ", value: "8" },
            { label: "Вопросов в сутки: гость", value: "15" },
            { label: "Вопросов в сутки: аккаунт", value: "120" },
            { label: "Дневной бюджет токенов", value: "2 000 000" },
          ].map((limit) => (
            <div key={limit.label} className="flex items-baseline justify-between gap-3">
              <dt className="text-[14px] opacity-80">{limit.label}</dt>
              <dd className="font-mono text-[16px] font-bold">{limit.value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </>
  );
}
