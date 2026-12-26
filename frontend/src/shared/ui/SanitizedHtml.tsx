"use client";

import { useMemo } from "react";

import { sanitizeUserHtml } from "@/shared/lib/sanitize";

type SanitizedHtmlProps = { html: string; className?: string };

/** Рендерит HTML пользовательского происхождения, очищая его перед вставкой. */
export function SanitizedHtml({ html, className = "" }: SanitizedHtmlProps) {
  const clean = useMemo(() => sanitizeUserHtml(html), [html]);

  return <div className={className} dangerouslySetInnerHTML={{ __html: clean }} />;
}
