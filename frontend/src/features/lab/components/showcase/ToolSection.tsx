import type { ReactNode } from "react";

/**
 * Один инструмент витрины: кодовое имя, что это — и сам блок под ними.
 *
 * Имя крупно и цветом акцента: ради него страница и существует. По нему
 * инструмент называют в задачах (`docs/guides/tools.md`), и глаз должен находить
 * его раньше, чем сам блок.
 */

type ToolSectionProps = {
  /** Якорь раздела: на него ссылается оглавление. */
  id: string;
  /** Кодовое имя целиком, вместе с исполнителем: «Пульт на Архиве». */
  code: string;
  /** Что это обычными словами: «консоль · SQL». */
  kind: string;
  /** Когда этим пользоваться — одна-две фразы. */
  about: string;
  children: ReactNode;
};

export function ToolSection({ id, code, kind, about, children }: ToolSectionProps) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-14 scroll-mt-24">
      <p className="m-0 text-[12px] font-bold tracking-[0.12em] uppercase opacity-55">{kind}</p>
      <h3
        id={`${id}-title`}
        className="mt-1 mb-2 font-[family-name:var(--font-heading)] text-[26px] text-[var(--color-accent)]"
      >
        {code}
      </h3>
      <p className="mt-0 mb-5">{about}</p>
      {children}
    </section>
  );
}

type ToolCardProps = {
  code: string;
  kind: string;
  about: string;
  /** Где его увидеть или как запустить: подпись под описанием. */
  children?: ReactNode;
};

/** Инструмент без собственного блока на странице: исполнитель, команда, агент. */
export function ToolCard({ code, kind, about, children }: ToolCardProps) {
  // `div`, а не `li`: карточки стоят внутри `art-body`, и стили статьи
  // навешивают на элементы списка маркеры и отступы текста.
  return (
    <div className="rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-surface)] p-5">
      <p className="m-0 text-[11.5px] font-bold tracking-[0.12em] uppercase opacity-55">{kind}</p>
      <p className="mt-1 mb-2 font-[family-name:var(--font-heading)] text-[22px] text-[var(--color-accent)]">
        {code}
      </p>
      <p className="mt-0 mb-3 text-[14.5px] leading-[1.55]">{about}</p>
      {children}
    </div>
  );
}
