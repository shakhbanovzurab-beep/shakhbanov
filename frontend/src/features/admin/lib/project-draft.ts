import type { ProjectAdmin } from "@/features/admin/api/queries";

/**
 * Черновик формы проекта.
 *
 * Числа здесь строки: поле ввода отдаёт строку, и хранить их числом значит
 * превращать пустое поле в `NaN` при каждом нажатии. Приведение к числу
 * происходит один раз, при отправке.
 *
 * Стек — строка через запятую: это самый короткий способ ввести три метки,
 * и он не требует отдельного редактора списка ради поля, которое заполняют
 * раз в год.
 */
export type Draft = {
  slug: string;
  name: string;
  href: string;
  logo_url: string;
  since_year: string;
  summary_ru: string;
  summary_en: string;
  stack: string;
  position: string;
  is_published: boolean;
};

/** Пустая форма нового проекта: год по умолчанию — текущий. */
export function blankDraft(): Draft {
  return {
    slug: "",
    name: "",
    href: "",
    logo_url: "",
    since_year: String(new Date().getFullYear()),
    summary_ru: "",
    summary_en: "",
    stack: "",
    position: "0",
    is_published: false,
  };
}

/** Существующий проект в виде черновика формы. */
export function draftOf(project: ProjectAdmin): Draft {
  return {
    slug: project.slug,
    name: project.name,
    href: project.href,
    logo_url: project.logo_url,
    since_year: String(project.since_year),
    summary_ru: project.summary_ru,
    summary_en: project.summary_en,
    stack: project.stack.join(", "),
    position: String(project.position),
    is_published: project.is_published,
  };
}

/** Тело запроса: строки формы приводятся к типам, которых ждёт API. */
export function payloadOf(draft: Draft) {
  return {
    slug: draft.slug.trim(),
    name: draft.name.trim(),
    href: draft.href.trim(),
    logo_url: draft.logo_url.trim(),
    since_year: Number(draft.since_year),
    summary_ru: draft.summary_ru.trim(),
    summary_en: draft.summary_en.trim(),
    // Пустые метки отбрасываются здесь, а не на сервере: «LLM, , RAG» —
    // это опечатка ввода, а не запрос завести метку без имени.
    stack: draft.stack
      .split(",")
      .map((item) => item.trim())
      .filter((item) => item.length > 0),
    position: Number(draft.position),
    is_published: draft.is_published,
  };
}

/**
 * Разбирает отказ сервера: у ошибки есть причина, и её нужно показать.
 *
 * Форматов два. Свои ошибки приложение отдаёт как `{error: {message}}`,
 * а на непрошедшей проверке схемы FastAPI отвечает своим `detail` — и
 * именно там лежит объяснение, почему поле не годится.
 */
export async function explainFailure(response: Response): Promise<string> {
  const body = (await response.json().catch(() => ({}))) as {
    error?: { message?: string };
    detail?: { msg?: string }[];
  };
  return body.error?.message ?? body.detail?.[0]?.msg ?? `Ошибка ${response.status}`;
}
