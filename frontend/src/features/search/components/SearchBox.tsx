"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useDeferredValue, useEffect, useRef, useState } from "react";

import type { CategoryRead, Locale, PostCard as PostCardData } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

type SearchResult = { post: PostCardData; snippet: string };

const MIN_QUERY_LENGTH = 2;
const DEBOUNCE_MS = 220;

type SearchBoxProps = {
  locale: Locale;
  categories: CategoryRead[];
  recommendations: PostCardData[];
  initialQuery: string;
  labels: {
    placeholder: string;
    sections: string;
    recsTitle: string;
    emptyTitle: string;
    emptyLead: string;
    found: string;
    of: string;
  };
};

/**
 * Поиск по блогу.
 *
 * Слева фасет рубрик со счётчиками, справа результаты. До ввода запроса и
 * при пустой выдаче показываются рекомендации — как в прототипе.
 */
export function SearchBox({
  locale,
  categories,
  recommendations,
  initialQuery,
  labels,
}: SearchBoxProps) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(initialQuery);
  const [category, setCategory] = useState<string | null>(null);
  // Результат хранится вместе с запросом, которому принадлежит: так его
  // видимость выводится при рендере, а не сбрасывается из эффекта.
  const [answer, setAnswer] = useState<{ query: string; hits: SearchResult[]; total: number }>({
    query: "",
    hits: [],
    total: 0,
  });

  // Ввод остаётся отзывчивым: список перерисовывается по отложенному значению.
  const deferredQuery = useDeferredValue(query);
  const trimmed = deferredQuery.trim();
  const isQueryLongEnough = trimmed.length >= MIN_QUERY_LENGTH;
  const isAnswerFresh = answer.query === trimmed;
  const isLoading = isQueryLongEnough && !isAnswerFresh;

  // Чужой язык в выдачу не попадает, даже если API его вернул (D-05).
  const hits = isAnswerFresh ? answer.hits.filter((hit) => hit.post.locale === locale) : [];
  const results = category
    ? hits.filter((hit) => hit.post.category?.slug === category)
    : hits;

  // Фокус ставим программно и только на пустой странице поиска: атрибут
  // autofocus увёл бы фокус и при возврате к уже показанным результатам.
  useEffect(() => {
    if (initialQuery.trim().length === 0) inputRef.current?.focus();
  }, [initialQuery]);

  useEffect(() => {
    const current = deferredQuery.trim();
    if (current.length < MIN_QUERY_LENGTH) return;

    const controller = new AbortController();

    // Запрос уходит не на каждое нажатие: пауза отсекает промежуточный ввод.
    const timer = setTimeout(() => {
      // Язык передаётся явно: запрос уходит из браузера, и без параметра
      // бэкенд возьмёт его из `Accept-Language`, то есть из настроек браузера,
      // а не со страницы, на которой открыт поиск.
      fetch(`/api/v1/search/?q=${encodeURIComponent(current)}&limit=20&locale=${locale}`, {
        signal: controller.signal,
        // Поиск обязан показывать текущее состояние блога. Ответ приходит без
        // заголовков кэширования, и браузер вправе придержать его по своему
        // усмотрению — из-за этого свежий материал находился не сразу.
        cache: "no-store",
      })
        .then((response) => (response.ok ? response.json() : { hits: [], total: 0 }))
        .then((data: { hits?: SearchResult[]; total?: number }) =>
          setAnswer({ query: current, hits: data.hits ?? [], total: data.total ?? 0 }),
        )
        .catch(() => setAnswer({ query: current, hits: [], total: 0 }));
    }, DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [deferredQuery, locale]);

  const isIdle = !isQueryLongEnough;
  const isEmpty = isQueryLongEnough && !isLoading && results.length === 0;

  return (
    <>
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          router.push(localizedPath(`/search?q=${encodeURIComponent(query.trim())}`, locale));
        }}
        className="flex items-center gap-4 rounded-full border border-[var(--color-divider)] bg-[var(--color-surface)] px-[26px] py-5"
      >
        <span aria-hidden className="text-[20px] opacity-60">
          ⌕
        </span>
        <input
          ref={inputRef}
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={labels.placeholder}
          aria-label={labels.placeholder}
          className="min-w-0 flex-1 border-0 bg-transparent font-[family-name:var(--font-heading)] text-[26px] tracking-[-0.02em] outline-none"
        />
      </form>

      <div className="mt-10 grid items-start gap-11 @min-[900px]/app:grid-cols-[220px_1fr]">
        <div>
          <p className="mb-3.5 text-[11px] tracking-[0.18em] uppercase opacity-60">
            {labels.sections}
          </p>
          <div className="flex flex-col gap-0.5">
            {categories.map((item) => {
              const isActive = category === item.slug;
              return (
                <button
                  key={item.slug}
                  type="button"
                  onClick={() => setCategory(isActive ? null : item.slug)}
                  aria-pressed={isActive}
                  className="lift flex gap-2.5 rounded-[14px] px-3.5 py-[9px] text-[14px] font-semibold hover:bg-[var(--color-surface)]"
                  style={{
                    background: isActive ? "var(--color-accent)" : "transparent",
                    color: isActive ? "var(--color-bg)" : "inherit",
                  }}
                >
                  <span className="flex-1 text-left">{item.name}</span>
                  <span className="opacity-60">{item.post_count}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div aria-live="polite">
          {isQueryLongEnough && !isLoading ? (
            <p className="mb-[18px] text-[14px] opacity-64">
              {labels.found} {results.length} {labels.of} {answer.total}
            </p>
          ) : null}

          {isIdle ? (
            <h2 className="m-0 mb-1.5 text-[24px] tracking-[-0.025em]">{labels.recsTitle}</h2>
          ) : null}

          <div className="flex flex-col">
            {(isIdle ? recommendations.map((post) => ({ post, snippet: post.lead })) : results).map(
              (hit) => (
                <Link
                  key={hit.post.id}
                  href={localizedPath(postPath(hit.post), locale)}
                  className="lift rounded-[18px] border-t border-[var(--color-divider)] px-4 py-6 hover:bg-[var(--color-surface)]"
                >
                  <span className="mb-2 block text-[11px] tracking-[0.06em] opacity-64">
                    {hit.post.category?.name ?? ""}
                  </span>
                  <span className="block font-[family-name:var(--font-heading)] text-[26px] leading-[1.12] tracking-[-0.02em]">
                    {hit.post.title}
                  </span>
                  <span className="mt-2 block text-[16px] opacity-74">{hit.snippet}</span>
                </Link>
              ),
            )}
          </div>

          {isEmpty ? (
            <>
              <div className="rounded-[32px] border border-dashed border-[var(--color-divider)] px-5 py-[70px] text-center">
                <p className="font-[family-name:var(--font-heading)] text-[24px] tracking-[-0.02em]">
                  {labels.emptyTitle}
                </p>
                <p className="mt-2.5 opacity-70">{labels.emptyLead}</p>
              </div>
              <h2 className="mt-9 mb-3 text-[24px] tracking-[-0.025em]">{labels.recsTitle}</h2>
              <div className="flex flex-col">
                {recommendations.map((post) => (
                  <Link
                    key={post.id}
                    href={localizedPath(postPath(post), locale)}
                    className="lift rounded-[16px] border-t border-[var(--color-divider)] px-4 py-5 hover:bg-[var(--color-surface)]"
                  >
                    <span className="mb-1.5 block text-[11px] tracking-[0.06em] opacity-64">
                      {post.category?.name ?? ""}
                    </span>
                    <span className="block font-[family-name:var(--font-heading)] text-[22px] leading-[1.15] tracking-[-0.02em]">
                      {post.title}
                    </span>
                  </Link>
                ))}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </>
  );
}
