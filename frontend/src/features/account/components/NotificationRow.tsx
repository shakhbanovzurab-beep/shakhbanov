"use client";

import Link from "next/link";

import type { Locale } from "@/shared/api/types";
import type { NotificationItem } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDateTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { Avatar } from "@/shared/ui/Avatar";

/**
 * Строка ленты уведомлений: кто, что, где и когда, переход к реплике.
 *
 * Отметка прочитанного и удаление действуют на всю свёрнутую группу; как
 * именно, решает вкладка — строка только зовёт её.
 */
export function NotificationRow({
  item,
  locale,
  readOne,
  remove,
}: {
  item: NotificationItem;
  locale: Locale;
  readOne: (item: NotificationItem) => Promise<void>;
  remove: (item: NotificationItem) => Promise<void>;
}) {
  const t = getDictionary(locale);
  return (
    <li className="border-t border-[var(--color-divider)]">
      <div
        className="flex items-start gap-3.5 rounded-[16px] px-3.5 py-4"
        style={{ background: item.is_unread ? "var(--color-bg)" : "transparent" }}
      >
        <span
          aria-hidden
          className="mt-[9px] size-2 flex-none rounded-full"
          style={{
            background: item.is_unread ? "var(--color-accent)" : "var(--color-divider)",
          }}
        />
        {item.actor ? (
          <Avatar
            name={item.actor.display_name}
            src={item.actor.avatar_url}
            size={36}
            className="mt-0.5"
            tone="bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-800)]"
          />
        ) : null}

        <div className="min-w-0 flex-1">
          <p className="m-0 text-[14.5px] leading-[1.5]">
            {item.actor ? <b>{item.actor.display_name} </b> : null}
            {item.title}
            {item.group_count > 1 ? (
              <span className="opacity-70"> · {item.group_count}</span>
            ) : null}
          </p>
          {item.excerpt ? (
            <p className="m-0 mt-1.5 border-l-2 border-[var(--color-divider)] pl-3 text-[13.5px] leading-[1.55] opacity-80">
              {item.excerpt}
            </p>
          ) : null}
          <p className="m-0 mt-1.5 text-[13px] opacity-64">
            {item.post_title ? `${item.post_title} · ` : ""}
            {formatDateTime(item.created_at, locale)}
          </p>
          <div className="mt-2 flex flex-wrap gap-3">
            {item.url ? (
              <Link
                href={localizedPath(item.url, locale)}
                onClick={() => void readOne(item)}
                className="text-[13px] font-bold text-[var(--color-accent-700)]"
              >
                {t.notifOpen}
              </Link>
            ) : null}
            {item.is_unread ? (
              <button
                type="button"
                onClick={() => void readOne(item)}
                className="text-[13px] font-bold opacity-70 hover:opacity-100"
              >
                {t.notifMarkRead}
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => void remove(item)}
              className="text-[13px] font-bold text-[var(--color-danger)] opacity-80 hover:opacity-100"
            >
              {t.delete}
            </button>
          </div>
        </div>
      </div>
    </li>
  );
}
