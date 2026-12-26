import type { Locale } from "@/shared/api/types";

export type Theme = "light" | "dark" | "system";

export type UserSettings = {
  email_digest: boolean;
  /** Понедельник — 0, как в `Date.getDay()` со сдвигом; см. `weekdayName`. */
  digest_weekday: number;
  digest_hour: number;
  timezone: string;
  reply_notifications: boolean;
  reply_emails: boolean;
  /** Колокольчик о новых статьях; новости сюда не входят. */
  post_notifications: boolean;
  /** Категории push: действуют на все подписанные устройства читателя. */
  push_replies: boolean;
  push_reactions: boolean;
  push_posts: boolean;
  push_account: boolean;
  personalized_feed: boolean;
  profile_public: boolean;
};

/** Начатая смена почты, ждущая кода с нового адреса. */
export type PendingEmailChange = {
  new_email: string;
  expires_at: string;
  sends_left: number;
};

/**
 * Ссылки профиля на внешние площадки.
 *
 * Набор задан сервером и закрыт: он же проверяет адреса и приводит их к
 * одному виду. Здесь — только то, что вернулось.
 */
export type ProfileLinkKey = "telegram" | "github" | "linkedin" | "x";
export type ProfileLinks = Partial<Record<ProfileLinkKey, string>>;

export type User = {
  id: string;
  email: string;
  display_name: string;
  slug: string;
  bio: string | null;
  avatar_url: string | null;
  links: ProfileLinks;
  role: "reader" | "author" | "editor" | "admin";
  locale: Locale;
  theme: Theme;
  created_at: string;
  /** Версия профиля: возвращается в PATCH и защищает от правки поверх чужой. */
  updated_at: string;
  email_verified: boolean;
  /** Есть ли у аккаунта пароль: вход по ссылке из письма его не заводит. */
  has_password: boolean;
  /** Входит через Яндекс ID или VK ID: удаление подтверждается одной почтой. */
  service_login: boolean;
  pending_email: PendingEmailChange | null;
  settings: UserSettings;
};

export type AuthorProfile = {
  id: string;
  display_name: string;
  slug: string;
  bio: string | null;
  avatar_url: string | null;
  links: ProfileLinks;
  posts_count: number;
  total_views: number;
  joined_at: string;
};

/** Способ входа через сторонний сервис, доступный прямо сейчас. */
export type OAuthProvider = {
  key: string;
  title: string;
  /** Идентификатор приложения у провайдера: не секрет, нужен фирменной кнопке. */
  client_id: string;
};

/** Начало похода к сервису: адрес перехода и то, что нужно виджету VK ID. */
export type OAuthStart = {
  url: string;
  state: string;
  code_challenge: string;
  redirect_uri: string;
};

/** Подключённый к аккаунту сервис. */
export type OAuthLink = {
  provider: string;
  title: string;
  email: string | null;
  linked_at: string;
};

export type SessionInfo = {
  id: string;
  browser: string;
  os: string;
  /** Адрес урезан до подсети: узнать устройство можно, найти дом — нет. */
  ip_hint: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  is_current: boolean;
};

/** Подписанное на push устройство. Адреса подписки здесь нет намеренно. */
export type PushDevice = {
  id: string;
  /** «Chrome · Android»: по ней читатель узнаёт своё устройство. */
  device_label: string;
  created_at: string;
  last_success_at: string | null;
  /** Отказы подряд: больше нуля — устройство, возможно, уже недоступно. */
  failures: number;
};

/** Push у читателя: настроен ли сервер и какие устройства подписаны. */
export type PushState = {
  enabled: boolean;
  /** Открытый ключ VAPID — `applicationServerKey` подписки. */
  public_key: string | null;
  devices: PushDevice[];
  /** Известна ли серверу подписка того браузера, который спрашивает. */
  this_device: boolean;
};
