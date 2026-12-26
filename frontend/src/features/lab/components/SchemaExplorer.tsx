"use client";

import { useEffect, useState } from "react";

import { useLabApi } from "../api/LabApiProvider";
import { fill, type LabLabels } from "../lib/labels";
import type { DatasetSchema, StorageObject, TableSchema } from "../types";

/**
 * Обзор данных, с которыми работает задание.
 *
 * Тот же слой знаний, который получает Leo: таблицы, колонки, типы, связи,
 * примеры строк и оговорки про учебный набор. Читателю он нужен ровно затем
 * же, зачем агенту, — чтобы не гадать, где лежит страна и как называется поле
 * с годом выпуска.
 *
 * Схема тянется только когда панель открыли: в статье с пятью заданиями
 * подгружать пять схем на всякий случай было бы расточительством.
 */

function TableCard({ table, labels }: { table: TableSchema; labels: LabLabels }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="rounded-[10px] border border-[var(--color-divider)]">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex w-full items-baseline gap-2 px-3 py-2 text-left"
      >
        <span className="font-mono text-[13px] font-bold">{table.name}</span>
        <span className="text-[11.5px] opacity-45 tabular-nums">
          {fill(labels.approxRows, { n: table.approx_rows })}
        </span>
        <span className="ml-auto text-[11.5px] opacity-45">{open ? "−" : "+"}</span>
      </button>

      <p className="px-3 pb-2 text-[12.5px] leading-[1.5] opacity-65">{table.note}</p>

      {open ? (
        <div className="border-t border-[var(--color-divider)] px-3 py-2">
          <p className="mb-1.5 text-[11px] font-bold tracking-[0.08em] uppercase opacity-50">
            {labels.columnsOf}
          </p>
          <ul className="flex flex-col gap-1">
            {table.columns.map((column) => (
              <li key={column.name} className="flex flex-wrap items-baseline gap-x-2 text-[12.5px]">
                <span className="font-mono font-bold">{column.name}</span>
                <span className="opacity-50">{column.type}</span>
                {column.primary_key ? (
                  <span className="rounded-full bg-[var(--color-accent-200)] px-1.5 text-[10px] font-bold tracking-[0.06em] text-[var(--color-accent-900)] uppercase">
                    pk
                  </span>
                ) : null}
                {column.references === undefined ? null : (
                  <span className="font-mono text-[11.5px] opacity-55">→ {column.references}</span>
                )}
                {column.note === null ? null : (
                  <span className="basis-full opacity-60">{column.note}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function ObjectCard({ object, labels }: { object: StorageObject; labels: LabLabels }) {
  return (
    <div className="rounded-[10px] border border-[var(--color-divider)] px-3 py-2">
      <p className="font-mono text-[12.5px] font-bold break-all">{object.path}</p>
      <p className="mt-1 text-[12.5px] opacity-65">{object.note}</p>
      <p className="mt-1 text-[11.5px] opacity-50">
        {object.format} · {(object.size_bytes / 1e6).toFixed(0)} МБ ·{" "}
        {object.partitioned_by.join(", ")}
      </p>
      <p className="mt-1.5 text-[11px] font-bold tracking-[0.08em] uppercase opacity-50">
        {labels.columnsOf}
      </p>
      <p className="font-mono text-[12px] leading-[1.6] opacity-75">
        {object.columns.map((column) => `${column.name}: ${column.type}`).join(" · ")}
      </p>
    </div>
  );
}

export function SchemaExplorer({
  datasetId,
  labels,
}: {
  datasetId: string | undefined;
  labels: LabLabels;
}) {
  const api = useLabApi();
  const [schema, setSchema] = useState<DatasetSchema | null>(null);

  useEffect(() => {
    if (datasetId === undefined) return undefined;
    const controller = new AbortController();
    void api
      .getDatasetSchema(datasetId, controller.signal)
      .then(setSchema)
      .catch(() => setSchema(null));
    return () => controller.abort();
  }, [api, datasetId]);

  if (datasetId === undefined) {
    return <p className="px-4 py-4 text-[13px] opacity-55">{labels.noDataset}</p>;
  }

  if (!schema) {
    return (
      <p role="status" className="px-4 py-4 text-[13px] opacity-55">
        {labels.dataTitle}…
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-3 px-4 py-3.5">
      <div>
        <p className="text-[14px] font-bold">{schema.title}</p>
        <p className="text-[12.5px] opacity-60">
          {schema.engine} · {schema.note}
        </p>
      </div>

      {schema.tables.length === 0 ? null : (
        <section className="flex flex-col gap-1.5">
          <p className="text-[11px] font-bold tracking-[0.08em] uppercase opacity-50">
            {labels.tables}
          </p>
          {schema.tables.map((table) => (
            <TableCard key={table.name} table={table} labels={labels} />
          ))}
        </section>
      )}

      {schema.objects.length === 0 ? null : (
        <section className="flex flex-col gap-1.5">
          <p className="text-[11px] font-bold tracking-[0.08em] uppercase opacity-50">
            {labels.files}
          </p>
          {schema.objects.map((object) => (
            <ObjectCard key={object.path} object={object} labels={labels} />
          ))}
        </section>
      )}

      {schema.relations.length === 0 ? null : (
        <section>
          <p className="mb-1 text-[11px] font-bold tracking-[0.08em] uppercase opacity-50">
            {labels.relations}
          </p>
          <ul className="flex flex-col gap-0.5 font-mono text-[12px] opacity-75">
            {schema.relations.map((relation) => (
              <li key={relation.on}>{relation.on}</li>
            ))}
          </ul>
        </section>
      )}

      {schema.caveats.length === 0 ? null : (
        <section>
          <p className="mb-1 text-[11px] font-bold tracking-[0.08em] uppercase opacity-50">
            {labels.caveats}
          </p>
          <ul className="flex list-disc flex-col gap-1 pl-4 text-[12.5px] leading-[1.5] opacity-70">
            {schema.caveats.map((caveat) => (
              <li key={caveat}>{caveat}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
