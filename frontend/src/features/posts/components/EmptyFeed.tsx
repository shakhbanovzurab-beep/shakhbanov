/** Пустая выдача: заголовок и подсказка вместо голого списка из нуля строк. */
export function EmptyState({ title, lead }: { title: string; lead: string }) {
  return (
    <div className="mt-8 rounded-[32px] border border-dashed border-[var(--color-divider)] px-5 py-[70px] text-center">
      <p className="font-[family-name:var(--font-heading)] text-[24px] tracking-[-0.02em]">
        {title}
      </p>
      <p className="mt-2.5 opacity-70">{lead}</p>
    </div>
  );
}
