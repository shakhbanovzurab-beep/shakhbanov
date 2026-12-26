/** Поле формы: подпись слева, пометка («необязательно») справа, ввод под ними. */
export function FieldRow({
  id,
  label,
  hint,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <label id={`${id}-label`} htmlFor={id} className="text-[17px] font-semibold">
          {label}
        </label>
        {hint ? (
          <span id={`${id}-hint`} className="text-[14px] opacity-70">
            {hint}
          </span>
        ) : null}
      </div>
      {children}
    </div>
  );
}

export const FIELD =
  "w-full rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-6 py-4 text-[16px] outline-none placeholder:opacity-55 focus:border-[var(--color-accent)]";
