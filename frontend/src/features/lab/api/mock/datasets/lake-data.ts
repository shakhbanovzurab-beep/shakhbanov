/**
 * Строки учебного озера данных.
 *
 * Кластера Spark пока нет, но задание «прочитайте датасет и посчитайте
 * среднее по группам» должно давать настоящие числа: без них читатель не
 * отличит верный код от неверного. Строки генерируются тем же приёмом, что и
 * учебная база: детерминированно, чтобы сервер и браузер сошлись.
 */

import type { CellValue } from "../../../types";

export type LakeRow = Record<string, CellValue>;

function makeRandom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return state / 2147483648;
  };
}

const random = makeRandom(773311);

function pick<T>(items: readonly T[]): T {
  return items[Math.floor(random() * items.length)];
}

const PAYMENTS = ["card", "cash", "wallet", "voucher"] as const;
const EVENTS = ["view", "cart", "purchase"] as const;
const PATHS = ["/", "/blog", "/blog/sql", "/pricing", "/api/v1/posts", "/static/app.js"] as const;

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

const TAXI: LakeRow[] = Array.from({ length: 1200 }, (_, index) => {
  const month = 1 + Math.floor(random() * 3);
  const day = 1 + Math.floor(random() * 27);
  const hour = Math.floor(random() * 24);
  const distance = Number((0.4 + random() * 18).toFixed(2));
  return {
    trip_id: index + 1,
    pickup_at: `2024-${pad(month)}-${pad(day)} ${pad(hour)}:00:00`,
    dropoff_at: `2024-${pad(month)}-${pad(day)} ${pad((hour + 1) % 24)}:00:00`,
    passenger_count: 1 + Math.floor(random() * 4),
    trip_distance: distance,
    // Тариф зависит от расстояния: иначе среднее по группам не отличалось бы
    // и задание про агрегацию теряло смысл.
    fare_amount: Number((2.5 + distance * 2.4 + random() * 3).toFixed(2)),
    payment_type: pick(PAYMENTS),
    pickup_month: `2024-${pad(month)}`,
  };
});

const RETAIL: LakeRow[] = Array.from({ length: 1500 }, () => {
  const day = 1 + Math.floor(random() * 14);
  const type = pick(EVENTS);
  return {
    user_id: 1000 + Math.floor(random() * 300),
    session_id: `s-${Math.floor(random() * 900)}`,
    event_type: type,
    product_id: 1 + Math.floor(random() * 60),
    price: Number((5 + random() * 200).toFixed(2)),
    event_ts: `2024-03-${pad(day)} ${pad(Math.floor(random() * 24))}:30:00`,
    event_date: `2024-03-${pad(day)}`,
  };
});

const LOGS: LakeRow[] = Array.from({ length: 900 }, () => {
  const day = 1 + Math.floor(random() * 7);
  const roll = random();
  return {
    ts: `2024-03-${pad(day)}T${pad(Math.floor(random() * 24))}:15:00Z`,
    path: pick(PATHS),
    // Ошибок заметно меньше, чем успешных ответов: доля 5xx — типичная
    // учебная метрика, и она должна быть маленькой, но ненулевой.
    status: roll > 0.94 ? 500 : roll > 0.88 ? 404 : 200,
    bytes: 300 + Math.floor(random() * 40000),
    user_agent: random() > 0.05 ? "Mozilla/5.0" : null,
    dt: `2024-03-${pad(day)}`,
  };
});

/** Данные по префиксу пути: ключом служит путь без завершающего слэша. */
export const LAKE_DATA: Record<string, LakeRow[]> = {
  "s3a://lab-datasets/taxi/trips": TAXI,
  "s3a://lab-datasets/retail/events": RETAIL,
  "s3a://lab-datasets/logs/nginx": LOGS,
};
