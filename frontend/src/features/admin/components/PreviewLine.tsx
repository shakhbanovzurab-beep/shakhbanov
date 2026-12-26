import type { PreviewBlock } from "@/features/admin/lib/markdown-preview";

/** Одна строка превью: кегль и отступы зависят только от вида блока. */
export function PreviewLine({ block }: { block: PreviewBlock }) {
  switch (block.kind) {
    case "h1":
      return (
        <p className="mb-3 font-[family-name:var(--font-heading)] text-[26px] leading-[1.15] font-bold tracking-[-0.03em]">
          {block.text}
        </p>
      );
    case "h2":
      return (
        <p className="mt-6 mb-2.5 font-[family-name:var(--font-heading)] text-[20px] leading-[1.2] font-bold tracking-[-0.02em]">
          {block.text}
        </p>
      );
    case "quote":
      return (
        <p className="my-4 rounded-[14px] bg-[var(--color-surface)] px-4 py-3.5 font-[family-name:var(--font-heading)] text-[16px] leading-[1.4]">
          {block.text}
        </p>
      );
    case "code":
      return (
        <pre className="my-4 overflow-auto rounded-[14px] bg-[var(--color-surface)] p-3.5 font-mono text-[13px] leading-[1.6] whitespace-pre">
          {block.text}
        </pre>
      );
    default:
      return <p className="mb-3 text-[15px] leading-[1.65] opacity-80">{block.text}</p>;
  }
}
