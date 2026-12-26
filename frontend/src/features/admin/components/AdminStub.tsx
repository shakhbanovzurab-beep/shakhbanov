/**
 * Заглушка раздела админки.
 *
 * Прототип рисует такую же: шесть разделов из двенадцати он объявляет
 * «следующей очередью» и не проектирует. Придумывать их вёрстку самому —
 * значит расходиться с макетом, поэтому здесь ровно его текст.
 */
export function AdminStub({ title }: { title: string }) {
  return (
    <div className="fu rounded-[28px] border border-dashed border-[var(--color-divider)] px-10 py-[90px] text-center">
      <p className="font-[family-name:var(--font-heading)] text-[22px] font-bold tracking-[-0.02em]">
        {title}
      </p>
      <p className="mx-auto mt-3 max-w-[46ch] leading-[1.6] opacity-70">
        Раздел следующей очереди — в дизайн-пакете он не спроектирован.
      </p>
    </div>
  );
}
