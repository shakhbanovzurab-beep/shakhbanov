/**
 * Плашки-заглушки с эффектом shimmer.
 *
 * Показываются, пока грузится секция. Держат ту же высоту, что и настоящий
 * контент, — иначе при подстановке страница дёргается.
 */
function SkeletonCard({ minHeight = 260 }: { minHeight?: number }) {
  return (
    <div
      aria-hidden
      style={{ minHeight }}
      className="skeleton rounded-[20px] border border-[var(--color-divider)]"
    />
  );
}

/** Сетка заглушек под ленту материалов. */
export function SkeletonGrid({ count = 3, label }: { count?: number; label: string }) {
  return (
    <div role="status" aria-label={label} className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      {Array.from({ length: count }, (_, index) => (
        <SkeletonCard key={`skeleton-${index}`} />
      ))}
      <span className="sr-only">{label}</span>
    </div>
  );
}
