import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { fetchModerationQueue } from "@/features/admin/api/queries";
import { AdminHeader } from "@/features/admin/components/AdminHeader";
import { AdminNav } from "@/features/admin/components/AdminNav";
import { fetchCurrentUser } from "@/features/auth/api/queries";
import { adminPath } from "@/shared/lib/admin-path";

/** Админка не индексируется и не кэшируется ни при каких условиях. */
export const metadata: Metadata = {
  title: "Админка",
  robots: { index: false, follow: false, nocache: true },
};
export const dynamic = "force-dynamic";

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  const basePath = adminPath();
  const user = await fetchCurrentUser();
  if (!user) redirect(`/auth?next=${encodeURIComponent(basePath)}`);
  // Права проверяет и бэкенд на каждом запросе; здесь — чтобы не рисовать
  // читателю раздел, который всё равно ответит 403.
  if (user.role !== "admin" && user.role !== "author") redirect("/");

  const queue = await fetchModerationQueue().catch(() => []);

  return (
    <div className="adm flex min-h-screen">
      <AdminNav basePath={basePath} badges={{ "/moderation": queue.length }} />
      <main className="adm-main flex min-w-0 flex-1 flex-col">
        <AdminHeader basePath={basePath} />
        <div className="adm-pad flex-1 px-8 pt-7 pb-20">{children}</div>
      </main>
    </div>
  );
}
