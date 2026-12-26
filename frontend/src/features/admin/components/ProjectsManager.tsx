"use client";

import Image from "next/image";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { ProjectAdmin } from "@/features/admin/api/queries";
import { ProjectForm } from "@/features/admin/components/ProjectForm";
import type { Draft } from "@/features/admin/lib/project-draft";
import {
  blankDraft,
  draftOf,
  explainFailure,
  payloadOf,
} from "@/features/admin/lib/project-draft";

const API = "/api/v1/admin/projects";

const BUTTON =
  "rounded-[10px] border border-[var(--color-divider)] px-3 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)] disabled:opacity-50";

/** Сторона знака в строке списка. */
const ROW_LOGO = 40;

type RowProps = {
  project: ProjectAdmin;
  /** Ждёт ли строка подтверждения удаления — состояние живёт в списке. */
  isConfirming: boolean;
  isBusy: boolean;
  onEdit: (project: ProjectAdmin) => void;
  onTogglePublished: (project: ProjectAdmin) => void;
  onAskDelete: (project: ProjectAdmin) => void;
  onDelete: (project: ProjectAdmin) => void;
};

/** Строка списка: знак, название, состояние и три действия. */
function ProjectRow({
  project,
  isConfirming,
  isBusy,
  onEdit,
  onTogglePublished,
  onAskDelete,
  onDelete,
}: RowProps) {
  return (
    <li className="flex flex-wrap items-center gap-3 p-4">
      <Image
        src={project.logo_url}
        // Подписи нет: название проекта стоит текстом сразу справа.
        alt=""
        width={ROW_LOGO}
        height={ROW_LOGO}
        sizes={`${ROW_LOGO}px`}
        className="size-10 flex-none rounded-[10px] object-contain"
      />
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-bold">{project.name}</span>
        <span className="block text-[13px] opacity-64">
          {project.domain} · {project.since_year} · позиция {project.position}
        </span>
      </span>

      {project.is_published ? null : (
        <span className="rounded-full bg-[var(--color-surface)] px-2.5 py-1 text-[12px] font-bold">
          черновик
        </span>
      )}

      <button
        type="button"
        onClick={() => onTogglePublished(project)}
        disabled={isBusy}
        className={BUTTON}
      >
        {project.is_published ? "Снять с сайта" : "Показать"}
      </button>
      <button type="button" onClick={() => onEdit(project)} disabled={isBusy} className={BUTTON}>
        Править
      </button>
      {/* Удаление в два нажатия: проект удаляется насовсем, и один промах
          мышью не должен стирать карточку без переспроса. */}
      {isConfirming ? (
        <button
          type="button"
          onClick={() => onDelete(project)}
          disabled={isBusy}
          className={`${BUTTON} text-[var(--color-danger)]`}
        >
          Точно удалить
        </button>
      ) : (
        <button
          type="button"
          onClick={() => onAskDelete(project)}
          disabled={isBusy}
          className={BUTTON}
        >
          Удалить
        </button>
      )}
    </li>
  );
}

/**
 * Управление витриной проектов.
 *
 * Список и форма живут на одной странице намеренно: правка открывается
 * поверх того же списка, и разнесённые по двум страницам они заставляли бы
 * возвращаться назад после каждого сохранения.
 */
export function ProjectsManager({ projects }: { projects: ProjectAdmin[] }) {
  const router = useRouter();
  // `null` — форма закрыта, `""` — заводится новый проект, иначе правится
  // проект с таким идентификатором. Три состояния одним полем: два булевых
  // флага допускали бы «создаём и правим одновременно».
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(blankDraft);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();
  const [isUploading, startUpload] = useTransition();

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const openCreate = () => {
    setDraft(blankDraft());
    setEditing("");
    setError(null);
  };

  const openEdit = (project: ProjectAdmin) => {
    setDraft(draftOf(project));
    setEditing(project.id);
    setError(null);
  };

  const send = (method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown) => {
    setError(null);
    startTransition(async () => {
      const response = await fetch(path, {
        method,
        headers: body === undefined ? undefined : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      if (!response.ok) {
        setError(await explainFailure(response));
        return;
      }
      setEditing(null);
      setConfirming(null);
      // Список приезжает с сервера, и после записи его нужно перечитать:
      // без этого строка осталась бы с прежними значениями до перезагрузки.
      router.refresh();
    });
  };

  const save = () => {
    const payload = payloadOf(draft);
    if (editing) send("PATCH", `${API}/${editing}`, payload);
    else send("POST", API, payload);
  };

  const upload = (file: File) => {
    setError(null);
    startUpload(async () => {
      const form = new FormData();
      form.append("file", file);
      const response = await fetch("/api/v1/media/upload", { method: "POST", body: form });
      if (!response.ok) {
        setError(await explainFailure(response));
        return;
      }
      const data = (await response.json()) as { url: string };
      set("logo_url", data.url);
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <p className="flex-1 text-[14px] opacity-70">
          Проекты со страницы «Проекты». Черновик виден только здесь.
        </p>
        <button type="button" onClick={openCreate} className={BUTTON} disabled={isPending}>
          Добавить проект
        </button>
      </div>

      {error ? (
        <p role="alert" className="rounded-[12px] bg-[var(--color-surface)] p-3 text-[14px]">
          {error}
        </p>
      ) : null}

      {editing === null ? null : (
        <ProjectForm
          draft={draft}
          isNew={editing === ""}
          isSaving={isPending}
          isUploading={isUploading}
          onChange={set}
          onUpload={upload}
          onSubmit={save}
          onCancel={() => setEditing(null)}
        />
      )}

      {projects.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-[var(--color-divider)] p-8 text-center opacity-70">
          Проектов пока нет.
        </p>
      ) : (
        <ul className="divide-y divide-[var(--color-divider)] rounded-2xl border border-[var(--color-divider)]">
          {projects.map((project) => (
            <ProjectRow
              key={project.id}
              project={project}
              isConfirming={confirming === project.id}
              isBusy={isPending}
              onEdit={openEdit}
              onTogglePublished={(item) =>
                send("PATCH", `${API}/${item.id}`, { is_published: !item.is_published })
              }
              onAskDelete={(item) => setConfirming(item.id)}
              onDelete={(item) => send("DELETE", `${API}/${item.id}`)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
