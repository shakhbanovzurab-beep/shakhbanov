"use client";

import { useRouter } from "next/navigation";
import { useCallback, useDeferredValue, useEffect, useRef, useState } from "react";

import { playSwitchClick } from "@/features/analytics/lib/switch-sound";
import type { Locale, Page, PaletteResponse, PostCard as PostCardData } from "@/shared/api/types";
import { formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { applyTheme, readTheme } from "@/shared/lib/theme";
import { categoryPath, postPath } from "@/shared/lib/post-path";

import { PALETTE_OPEN_EVENT } from "../lib/palette-events";

import { ActionRow, Row, Section } from "./PaletteRows";

const MIN_QUERY_LENGTH = 2;
const DEBOUNCE_MS = 180;
/** Сколько материалов показать в палитре до ввода запроса. */
const IDLE_POSTS = 6;

/** Плашки рубрик чередуют тона — как в макете. */
const TINTS = [
  "bg-[var(--color-accent-200)]",
  "bg-[var(--color-accent-2-200)]",
  "bg-[var(--color-neutral-200)]",
  "bg-[var(--color-accent-300)]",
] as const;

type PaletteLabels = {
  hint: string;
  articles: string;
  actions: string;
  sections: string;
  switchTheme: string;
  openSearch: string;
  close: string;
};

/**
 * Командная палитра по ⌘K.
 *
 * Модальное окно 680px с секциями «Статьи», «Разделы» и «Действия».
 * Открывается по ⌘K или Ctrl+K, закрывается по Esc и клику по подложке.
 *
 * Язык приходит из макета, а не читается из документа: адреса, по которым
 * палитра уводит читателя, обязаны остаться в его языковой версии, а
 * материалы другого языка — не попасть в список, даже если API их вернул.
 */
export function CommandPalette({ labels, locale }: { labels: PaletteLabels; locale: Locale }) {
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [isOpen, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [answer, setAnswer] = useState<{ query: string; data: PaletteResponse | null }>({
    query: "",
    data: null,
  });

  const deferred = useDeferredValue(query);
  const trimmed = deferred.trim();

  const close = useCallback(() => {
    setOpen(false);
    setQuery("");
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!event.metaKey && !event.ctrlKey) return;
      // Сравниваем физическую клавишу: в кириллической раскладке event.key
      // приходит как «л», и проверка по букве ломала сочетание.
      if (event.code !== "KeyK" && event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      setOpen((value) => !value);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Поле поиска в шапке живёт в другой ветке дерева и просит открыться событием.
  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener(PALETTE_OPEN_EVENT, onOpen);
    return () => window.removeEventListener(PALETTE_OPEN_EVENT, onOpen);
  }, []);

  // Нативный <dialog> сам ловит фокус внутри окна и закрывается по Esc —
  // самодельная модалка требовала бы повторить это руками и хуже.
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      dialog.showModal();
      inputRef.current?.focus();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const current = deferred.trim();
    // Пустой запрос тоже уходит на сервер: до ввода палитра показывает
    // свежие материалы, а не одну секцию действий.
    if (current.length > 0 && current.length < MIN_QUERY_LENGTH) return;

    const controller = new AbortController();
    // До ввода запроса палитра показывает свежие материалы: поиск на пустой
    // строке ничего не находит, а пустое окно с одной секцией «Действия»
    // выглядит поломанным.
    // Язык обязателен в обоих адресах: палитра показывает заголовки
    // материалов и до ввода запроса, и после него.
    const url = current
      ? `/api/v1/search/palette?q=${encodeURIComponent(current)}&locale=${locale}`
      : `/api/v1/posts/?limit=${IDLE_POSTS}&locale=${locale}`;

    const timer = setTimeout(() => {
      // Тот же довод, что и в поиске: палитра показывает свежие материалы,
      // и придержанный браузером ответ делает её устаревшей.
      fetch(url, { signal: controller.signal, cache: "no-store" })
        .then((response) => (response.ok ? response.json() : null))
        .then((data: PaletteResponse | Page<PostCardData> | null) => {
          if (!data) return setAnswer({ query: current, data: null });
          const payload: PaletteResponse =
            "items" in data
              ? { posts: data.items, categories: [], actions: [] }
              : data;
          setAnswer({ query: current, data: payload });
        })
        .catch(() => setAnswer({ query: current, data: null }));
    }, current ? DEBOUNCE_MS : 0);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [deferred, isOpen, locale]);

  const fresh = isOpen && answer.query === trimmed ? answer.data : null;
  const posts = fresh ? fresh.posts.filter((post) => post.locale === locale) : [];
  const path = (href: string) => localizedPath(href, locale);
  const actionsHref = path(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search");

  const go = (href: string) => {
    close();
    router.push(href);
  };

  const switchTheme = () => {
    playSwitchClick();
    // Переключение и запоминание живут в одном месте на весь сайт: своя копия
    // здесь расходилась с кнопкой в шапке и с настройкой в кабинете.
    applyTheme(readTheme() === "dark" ? "light" : "dark");
    close();
  };

  return (
    <dialog
      ref={dialogRef}
      aria-label={labels.hint}
      onClose={close}
      className="palette fixed inset-0 m-0 h-full max-h-none w-full max-w-none justify-center bg-transparent pt-[12vh] backdrop:bg-[color-mix(in_srgb,var(--color-text)_45%,transparent)] backdrop:backdrop-blur-[6px] open:flex"
    >
      {/* Подложка закрывает окно штатной отправкой формы: обработчик на самом
          dialog был бы кликом по неинтерактивному элементу. */}
      <form method="dialog" className="absolute inset-0">
        <button type="submit" tabIndex={-1} aria-label={labels.close} className="size-full cursor-default" />
      </form>

      <div className="fu relative h-fit w-[min(680px,92vw)] overflow-hidden rounded-[28px] border border-[var(--color-divider)] bg-[var(--color-bg)] shadow-[var(--shadow-lg)]">
        <div className="flex items-center gap-3 border-b border-[var(--color-divider)] px-6 py-5">
          <span aria-hidden className="text-[19px] opacity-60">
            ⌕
          </span>
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={labels.hint}
            aria-label={labels.hint}
            className="flex-1 border-0 bg-transparent text-[20px] outline-none"
          />
          <kbd className="rounded-[7px] bg-[var(--color-surface)] px-2 py-1 text-[11px] font-bold opacity-74">
            ESC
          </kbd>
        </div>

        <div className="max-h-[52vh] overflow-auto p-2.5">
          {posts.length > 0 ? (
            <Section title={labels.articles}>
              {posts.map((post, index) => (
                <Row
                  key={post.id}
                  tint={TINTS[index % TINTS.length]}
                  badge={(post.category?.name ?? "—").slice(0, 2)}
                  title={post.title}
                  meta={`${post.category?.name ?? ""} · ${formatReadingTime(post.reading_time_minutes, locale)}`}
                  onSelect={() => go(path(postPath(post)))}
                />
              ))}
            </Section>
          ) : null}

          {fresh && fresh.categories.length > 0 ? (
            <Section title={labels.sections}>
              {fresh.categories.map((category, index) => (
                <Row
                  key={category.slug}
                  tint={TINTS[(index + 1) % TINTS.length]}
                  badge="#"
                  title={category.name}
                  meta=""
                  onSelect={() => go(path(categoryPath(category.slug)))}
                />
              ))}
            </Section>
          ) : null}

          <Section title={labels.actions}>
            <ActionRow glyph="◑" label={labels.switchTheme} onSelect={switchTheme} />
            <ActionRow
              glyph="⌕"
              label={labels.openSearch}
              onSelect={() => go(actionsHref)}
            />
          </Section>
        </div>
      </div>
    </dialog>
  );
}
