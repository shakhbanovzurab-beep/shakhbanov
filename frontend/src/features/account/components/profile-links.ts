/** Ссылки профиля на площадки: черновик полей и сравнение с сохранённым. */

import type { ProfileLinkKey } from "@/shared/api/account-types";
import { NETWORKS } from "@/shared/lib/networks";

export type LinkDraft = Record<ProfileLinkKey, string>;

/**
 * Поля ссылок из сохранённого профиля.
 *
 * Показываем то, что лежит на сервере, — уже приведённый адрес. Читатель
 * видит, куда ведёт ссылка, и очищает поле, чтобы её снять.
 */
export function linksOf(links: Partial<Record<ProfileLinkKey, string>>): LinkDraft {
  return {
    telegram: links.telegram ?? "",
    github: links.github ?? "",
    linkedin: links.linkedin ?? "",
    x: links.x ?? "",
  };
}

/** Различаются ли наборы ссылок — поле за полем. */
export function linksDiffer(left: LinkDraft, right: LinkDraft): boolean {
  return NETWORKS.some((key) => left[key].trim() !== right[key].trim());
}
