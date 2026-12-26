/**
 * Заголовок секции: H2 32px и подпись рядом по базовой линии.
 *
 * На узком экране подпись уходит отдельной строкой под заголовок: в одну
 * строку с заголовком и ссылкой «Все …» она не помещалась, сжималась в
 * столбик по слову и выталкивала ссылку за край экрана.
 */
export function SectionHead({
  id,
  title,
  hint,
  children,
}: {
  /** Для `aria-labelledby` секции, которую заголовок называет. */
  id?: string;
  title: string;
  hint?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-baseline gap-x-3.5 gap-y-1.5">
      <h2 id={id} className="m-0 min-w-0 text-[32px] tracking-[-0.03em]">
        {title}
      </h2>
      {hint ? (
        <span className="text-[13px] opacity-60 @max-[600px]/app:order-last @max-[600px]/app:basis-full">
          {hint}
        </span>
      ) : null}
      {children}
    </div>
  );
}
