import { fetchModerationQueue } from "@/features/admin/api/queries";
import { ModerationCard } from "@/features/admin/components/ModerationCard";

export default async function AdminModerationPage() {
  const queue = await fetchModerationQueue();

  return (
    <>

      {queue.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-[var(--color-divider)] px-6 py-20 text-center text-[16px] opacity-70">
          Всё разобрано
        </p>
      ) : (
        <div className="space-y-4">
          {queue.map((item) => (
            <ModerationCard key={item.id} item={item} />
          ))}
        </div>
      )}
    </>
  );
}
