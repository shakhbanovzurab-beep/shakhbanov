import type { PostCard } from "@/shared/api/types";

export type CommentAuthor = {
  id: string | null;
  display_name: string;
  slug: string | null;
  avatar_url: string | null;
  is_blog_author: boolean;
};

export type Comment = {
  id: string;
  author: CommentAuthor;
  body_html: string;
  created_at: string;
  depth: number;
  ups: number;
  downs: number;
  is_mine: boolean;
  can_edit: boolean;
  my_vote: number;
  is_top: boolean;
  attachments: { id: string; file_name: string; file_size: number; url: string }[];
  replies: Comment[];
};

export type NotificationKind =
  | "comment_reply"
  | "comment_like"
  | "comment_status"
  | "post_reaction"
  | "new_post_in_series"
  | "new_post"
  | "leo_digest"
  | "account";

export type NotificationActor = {
  display_name: string;
  slug: string | null;
  avatar_url: string | null;
};

export type NotificationItem = {
  id: string;
  kind: NotificationKind;
  actor: NotificationActor | null;
  title: string;
  excerpt: string | null;
  post_title: string | null;
  post_slug: string | null;
  comment_id: string | null;
  /** Куда ведёт нажатие: адрес материала с якорем на реплику. */
  url: string | null;
  created_at: string;
  is_unread: boolean;
  /** Сколько одинаковых событий свёрнуто в строку; 1 — обычное уведомление. */
  group_count: number;
  /** Что свёрнуто: «прочитать» и «удалить» действуют на всю группу. */
  group_ids: string[];
};

export type UnreadCount = { unread: number };

export type ModerationStatus = "pending" | "approved" | "rejected" | "spam";

export type MyComment = {
  id: string;
  body_md: string;
  body_html: string;
  status: ModerationStatus;
  created_at: string;
  ups: number;
  downs: number;
  replies_count: number;
  can_edit: boolean;
  post_title: string | null;
  post_slug: string | null;
  post_available: boolean;
  url: string | null;
};

export type FavoriteItem = {
  post_id: string;
  added_at: string;
  /** Материал сняли с публикации уже после сохранения — карточки нет. */
  post: PostCard | null;
};

export type FavoriteToggled = {
  post_id: string;
  is_favorite: boolean;
  total: number;
};

export type Note = {
  id: string;
  text: string;
  comment: string | null;
  post_id: string;
  post_slug: string | null;
  post_title: string | null;
  post_available: boolean;
  url: string | null;
  anchor_start: number | null;
  anchor_end: number | null;
  created_at: string;
  updated_at: string;
};
