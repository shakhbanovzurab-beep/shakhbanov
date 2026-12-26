"use client";

/**
 * Состояния списка: загрузка, пусто, ошибка.
 *
 * Вынесены в один модуль, потому что их четыре на каждый раздел кабинета, а
 * разделов семь. Без общего набора половина из двадцати восьми состояний
 * осталась бы «по умолчанию» — то есть пустым местом на экране, по которому
 * читатель не может понять, идёт ли загрузка, пусто ли у него или всё сломалось.
 */

/** Скелет списка: столько же строк, сколько обычно приходит с первой страницей. */
export function ListSkeleton({
  rows = 4,
  height = 92,
  label,
}: {
  rows?: number;
  height?: number;
  label: string;
}) {
  return (
    <div role="status" aria-label={label} className="flex flex-col gap-3">
      {Array.from({ length: rows }, (_, index) => (
        <div
          key={`row-${index}`}
          aria-hidden
          style={{ height }}
          className="skeleton w-full rounded-[22px] border border-[var(--color-divider)]"
        />
      ))}
      <span className="sr-only">{label}</span>
    </div>
  );
}

/** Пустое состояние: пунктирная рамка, заголовок, пояснение и, если есть, действие. */
export function EmptyState({
  title,
  lead,
  action,
}: {
  title: string;
  lead?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-[28px] border border-dashed border-[var(--color-divider)] px-5 py-[70px] text-center">
      <p className="font-[family-name:var(--font-heading)] text-[22px] tracking-[-0.02em]">
        {title}
      </p>
      {lead ? <p className="mx-auto mt-2.5 max-w-[42ch] opacity-70">{lead}</p> : null}
      {action ? <div className="mt-6 flex justify-center">{action}</div> : null}
    </div>
  );
}

/**
 * Ошибка загрузки с повтором.
 *
 * Повтор обязателен: сеть на телефоне отваливается чаще, чем кажется, и
 * единственная альтернатива кнопке — перезагрузка всей страницы, то есть
 * потеря того, что читатель уже успел набрать в соседней форме.
 */
export function ErrorState({
  message,
  retryLabel,
  onRetry,
}: {
  message: string;
  retryLabel: string;
  onRetry: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-[28px] border border-[var(--color-danger)] px-5 py-10 text-center"
    >
      <p className="m-0 text-[15px]">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="lift mt-4 inline-flex rounded-full border border-[var(--color-divider)] px-5 py-2.5 text-[14px] font-bold hover:bg-[var(--color-bg)]"
      >
        {retryLabel}
      </button>
    </div>
  );
}

/** Кнопка «показать ещё» для лент с курсором. */
export function LoadMore({
  label,
  loadingLabel,
  isLoading,
  onClick,
}: {
  label: string;
  loadingLabel: string;
  isLoading: boolean;
  onClick: () => void;
}) {
  return (
    <div className="mt-6 flex justify-center">
      <button
        type="button"
        onClick={onClick}
        disabled={isLoading}
        aria-busy={isLoading}
        className="lift inline-flex rounded-full border border-[var(--color-divider)] px-6 py-2.5 text-[14px] font-bold hover:bg-[var(--color-bg)] disabled:opacity-60"
      >
        {isLoading ? loadingLabel : label}
      </button>
    </div>
  );
}
