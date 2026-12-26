"use client";

import { useEffect, useId, useRef } from "react";

import { renderRsya } from "@/features/legal/lib/tracker-loaders";

/**
 * Рекламный блок РСЯ в правой колонке статьи.
 *
 * Показ запрашивается, только когда у блока появилась ширина: на узком
 * экране колонка скрыта, и объявление в невидимом блоке было бы показом,
 * которого никто не видел. Вырос экран — колонка открылась, и блок
 * показывается в тот же момент.
 *
 * Места под объявление заранее не держит: блок последний в колонке, под ним
 * ничего не сдвигается, а пустая рамка, когда аукцион ничего не дал или
 * сеть заблокирована, читателю ничего бы не дала. Пунктирная заглушка из
 * прототипа ушла по той же причине.
 *
 * У каждой статьи свой контейнер (`key` в колонке и `useId` здесь): РСЯ
 * повторяет показ того же блока только в новый контейнер со своим `id`.
 */
export function AdSlot({ blockId }: { blockId: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const containerId = `yandex_rtb_${blockId}-${useId().replace(/[^\w-]/g, "")}`;

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const observer = new ResizeObserver(() => {
      if (node.offsetWidth === 0) return;
      observer.disconnect();
      renderRsya(blockId, node.id);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [blockId]);

  return <div ref={ref} id={containerId} className="mt-[22px] min-w-0 shrink-0" />;
}
