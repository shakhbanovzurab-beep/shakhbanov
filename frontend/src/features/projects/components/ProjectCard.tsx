import Image from "next/image";

import type { ProjectsContent } from "@/features/projects/lib/projects";
import type { ProjectRead } from "@/shared/api/types";

/**
 * Сторона логотипа в карточке, в пикселях.
 *
 * Логотипы приезжают из админки разной величины и разных пропорций, поэтому
 * место под знак фиксировано, а картинка вписывается в него целиком
 * (`object-contain`): иначе высокий логотип растянул бы одну карточку в ряду
 * из трёх, а широкий — обрезался бы по краям.
 */
const LOGO_SIZE = 88;

type ProjectCardProps = {
  project: ProjectRead;
  content: ProjectsContent;
  /**
   * Стоит ли карточка в первом экране.
   *
   * Логотип верхнего ряда грузится сразу: он и есть то, за чем на страницу
   * пришли, а отложенный он приезжает последним и на секунду оставляет в
   * ряду три пустых квадрата.
   */
  priority?: boolean;
};

/**
 * Карточка проекта: знак, название, короткий рассказ и ссылка наружу.
 *
 * Ссылка одна и накрывает карточку целиком — так у клавиатуры и у
 * скринридера остаётся одна остановка на проект, а не три подряд с одним и
 * тем же адресом. Название лежит внутри ссылки и служит ей подписью,
 * поэтому `aria-label` здесь не нужен.
 */
export function ProjectCard({ project, content, priority = false }: ProjectCardProps) {
  return (
    <article className="lift flex h-full flex-col rounded-[28px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-7 transition-colors hover:bg-[var(--color-surface)]">
      <a
        href={project.href}
        // Внешний адрес: `noopener` закрывает новой вкладке доступ к этой,
        // `noreferrer` не отдаёт чужому сайту, с какой страницы пришли.
        target="_blank"
        rel="noopener noreferrer"
        className="flex flex-1 flex-col gap-5 no-underline"
      >
        <Image
          src={project.logo_url}
          // Подписи нет намеренно: название проекта стоит текстом сразу под
          // знаком, и озвученный логотип повторял бы его дважды подряд.
          alt=""
          width={LOGO_SIZE}
          height={LOGO_SIZE}
          priority={priority}
          sizes={`${LOGO_SIZE}px`}
          className="size-[88px] rounded-[20px] object-contain"
        />

        <div className="flex-1">
          <h2 className="m-0 mb-1 text-[24px] leading-tight tracking-[-0.02em]">{project.name}</h2>
          <p className="m-0 mb-4 text-[13px] font-bold tracking-wide opacity-64">
            {project.domain} · {project.since_year}
          </p>
          <p className="m-0 text-[16px] leading-[1.65] opacity-85">{project.summary}</p>
        </div>

        <span className="text-[15px] font-bold text-[var(--color-accent-700)]">
          {content.visit} →
        </span>
      </a>

      {/* Стек стоит вне ссылки: это описание проекта, а не ещё одна дорога
          на тот же сайт. Внутри ссылки он озвучивался бы как часть её имени.
          Пустой стек не оставляет за собой ни черты, ни отступа. */}
      {project.stack.length > 0 ? (
        <ul
          aria-label={content.stackLabel}
          className="m-0 mt-5 flex list-none flex-wrap gap-2 border-t border-[var(--color-divider)] p-0 pt-5"
        >
          {project.stack.map((item) => (
            <li
              key={item}
              className="rounded-full border border-[var(--color-divider)] px-3 py-1 text-[13px] font-bold"
            >
              {item}
            </li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}
