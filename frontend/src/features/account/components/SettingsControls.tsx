"use client";

/** Элементы вкладки настроек: раздел, строка, тумблер и сегментированный переключатель. */

/** Раздел настроек с заголовком. */
export function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mb-8">
      <h3 className="m-0 mb-1 text-[12px] font-bold tracking-[0.12em] uppercase opacity-55">
        {title}
      </h3>
      <div className="flex flex-col">{children}</div>
    </section>
  );
}

/** Строка настройки: подпись, пояснение и управление справа. */
export function Row({
  label,
  hint,
  children,
}: {
  label: string;
  hint: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-4 border-t border-[var(--color-divider)] py-4">
      <span className="flex-1">
        <span className="block text-[16px] font-semibold">{label}</span>
        <span className="block text-[13px] opacity-64">{hint}</span>
      </span>
      {children}
    </div>
  );
}

/**
 * Тумблер настройки.
 *
 * Дорожка 46×26, бегунок 20px, переезд .25s — метрики прототипа. Значение
 * переключается сразу и откатывается, если сервер отказал: настройка
 * обратима, и ждать ответ ради перекраски незачем.
 */
export function Toggle({
  label,
  hint,
  value,
  disabled,
  onChange,
}: {
  label: string;
  hint: string;
  value: boolean;
  disabled: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onChange(!value)}
      role="switch"
      aria-checked={value}
      disabled={disabled}
      className="flex w-full items-center gap-4 border-t border-[var(--color-divider)] py-4 text-left disabled:opacity-70"
    >
      <span className="flex-1">
        <span className="block text-[16px] font-semibold">{label}</span>
        <span className="block text-[13px] opacity-64">{hint}</span>
      </span>
      <span
        aria-hidden
        className="h-[26px] w-[46px] flex-none rounded-full p-[3px] transition-colors duration-[250ms]"
        style={{
          background: value
            ? "var(--color-accent)"
            : "color-mix(in srgb, var(--color-text) 18%, transparent)",
        }}
      >
        <span
          className="block size-5 rounded-full bg-white shadow-[var(--shadow-sm)] transition-transform duration-[250ms] ease-[cubic-bezier(.2,.7,.3,1)]"
          style={{ transform: value ? "translateX(20px)" : undefined }}
        />
      </span>
    </button>
  );
}

/** Сегментированный переключатель из трёх и менее вариантов. */
export function Segmented({
  value,
  options,
  onChange,
  groupLabel,
}: {
  value: string;
  options: { value: string; label: string }[];
  onChange: (next: string) => void;
  groupLabel: string;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={groupLabel}
      className="flex flex-none rounded-full bg-[var(--color-bg)] p-[3px]"
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="radio"
          aria-checked={value === option.value}
          onClick={() => onChange(option.value)}
          className="rounded-full px-3.5 py-1.5 text-[13px] font-bold transition-colors"
          style={
            value === option.value
              ? { background: "var(--color-surface)", color: "var(--color-accent-700)" }
              : { opacity: 0.65 }
          }
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
