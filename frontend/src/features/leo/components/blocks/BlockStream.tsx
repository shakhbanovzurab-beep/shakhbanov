"use client";

import { useMemo } from "react";

import { keyed } from "@/features/leo/lib/keyed";
import { groupIdentity, groupTools } from "@/features/leo/lib/tool-groups";
import type { Block } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

import { BlockRenderer } from "./BlockRenderer";
import { ToolTrace } from "./ToolTrace";

/**
 * Блоки одного хода.
 *
 * Отличие от прямого перебора одно: соседние следы инструментов собираются в
 * свёрнутый «Ход работы». Собирать их приходится здесь, а не в
 * `BlockRenderer`: тот видит блок по одному и про соседей не знает.
 */
export function BlockStream({ blocks, locale }: { blocks: readonly Block[]; locale: Locale }) {
  const groups = useMemo(() => keyed(groupTools(blocks), groupIdentity), [blocks]);

  return (
    <>
      {groups.map(({ key, item }) =>
        item.kind === "tools" ? (
          <ToolTrace key={key} tools={item.tools} locale={locale} />
        ) : (
          <BlockRenderer key={key} block={item.block} locale={locale} />
        ),
      )}
    </>
  );
}
