import "server-only";

import { apiFetch } from "@/shared/api/client";

export type Kpi = {
  key: string;
  label: string;
  value: string;
  delta: string;
  note: string;
  trend: "up" | "down" | "flat";
};

export type ChartPoint = { day: string; value: number };
export type HealthMetric = { label: string; value: string; ratio: number };
export type QueueItem = { text: string; meta: string; route: string; is_urgent: boolean };
export type TopPost = {
  position: number;
  title: string;
  slug: string;
  views: number;
  completion_rate: number;
};

export type Dashboard = {
  kpis: Kpi[];
  chart: ChartPoint[];
  health: HealthMetric[];
  queue: QueueItem[];
  top_posts: TopPost[];
};

export type PostRow = {
  id: string;
  title: string;
  slug: string;
  category: string | null;
  status: string;
  views: number;
  published_at: string | null;
};

export type PostCounters = { all: number; published: number; draft: number; scheduled: number };

export type ModerationItem = {
  id: string;
  author_name: string;
  author_initials: string;
  post_title: string;
  post_slug: string;
  body_md: string;
  created_at: string;
  status: string;
  ai_spam_score: number | null;
  ai_toxicity_score: number | null;
  ai_verdict: string | null;
  flag_label: string;
};

export type RankingConfig = {
  id: string;
  name: string;
  content_similarity: number;
  reading_history: number;
  freshness: number;
  popularity: number;
  diversity: number;
  cold_start_strategy: "popular" | "fresh" | "picks";
  freshness_half_life_days: number;
  updated_at: string;
};

export type QualityMetrics = {
  ctr_at_4: number;
  transition_completion_rate: number;
  catalog_coverage: number;
  repeat_rate: number;
  window_days: number;
};

export type SurfaceConfig = {
  surface: string;
  is_enabled: boolean;
  slot_count: number;
  ctr_7d: number;
  impressions_7d: number;
  clicks_7d: number;
};

/** Проект витрины целиком: оба языка и черновики — то, что правит админка. */
export type ProjectAdmin = {
  id: string;
  slug: string;
  name: string;
  href: string;
  domain: string;
  logo_url: string;
  since_year: number;
  summary_ru: string;
  summary_en: string;
  stack: string[];
  position: number;
  is_published: boolean;
};

export type LeoUsage = {
  conversations_7d: number;
  average_turns: number;
  cost_usd_7d: number;
  complaints_open: number;
};

/** Все данные админки персональны и требуют прав — кэшировать их нельзя. */
const STAFF = { withUser: true } as const;

export function fetchDashboard(): Promise<Dashboard> {
  return apiFetch<Dashboard>("/admin/dashboard", STAFF);
}

export function fetchAdminPosts(status?: string): Promise<PostRow[]> {
  const query = status ? `?status=${status}&limit=100` : "?limit=100";
  return apiFetch<PostRow[]>(`/admin/posts${query}`, STAFF);
}

export function fetchPostCounters(): Promise<PostCounters> {
  return apiFetch<PostCounters>("/admin/posts/counters", STAFF);
}

export function fetchModerationQueue(): Promise<ModerationItem[]> {
  return apiFetch<ModerationItem[]>("/moderation/comments?limit=100", STAFF);
}

export function fetchRankingConfig(): Promise<RankingConfig> {
  return apiFetch<RankingConfig>("/admin/recsys/ranking", STAFF);
}

export function fetchQuality(): Promise<QualityMetrics> {
  return apiFetch<QualityMetrics>("/admin/recsys/quality", STAFF);
}

export function fetchSurfaces(): Promise<SurfaceConfig[]> {
  return apiFetch<SurfaceConfig[]>("/admin/recsys/surfaces", STAFF);
}

export function fetchAdminProjects(): Promise<ProjectAdmin[]> {
  return apiFetch<ProjectAdmin[]>("/admin/projects", STAFF);
}

export function fetchLeoUsage(): Promise<LeoUsage> {
  return apiFetch<LeoUsage>("/admin/leo/usage", STAFF);
}
