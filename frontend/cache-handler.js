/**
 * Кэш инкрементальной отрисовки в Redis.
 *
 * По умолчанию Next держит его в памяти процесса и на диске контейнера. И то и
 * другое умирает при пересборке: из ста тысяч статей заранее собраны сто
 * (`generateStaticParams` ограничен намеренно), а остальные после каждого
 * развёртывания отрисовывались бы заново — каждая с обращением к самому
 * дорогому запросу в системе. Краулер, пришедший следом за выкаткой, устраивал
 * бы этим запросом стадо.
 *
 * Общий кэш решает и вторую задачу: пока он лежит в контейнере, второй экземпляр
 * фронтенда завести нельзя — у экземпляров разные представления о свежести.
 *
 * Отказ Redis не роняет страницу: кэш — ускорение, а не источник истины.
 * Промах просто означает отрисовку заново.
 */

const { createClient } = require("redis");

const PREFIX = "next:isr:";
const TAG_PREFIX = "next:tag:";
// Запись живёт до недели: дальше её всё равно вытеснит либо новая версия, либо
// сброс по метке. Потолок нужен, чтобы кэш не рос без границы.
const TTL_SECONDS = 60 * 60 * 24 * 7;

/** Единственный клиент на процесс: соединение переживает запросы. */
let shared = null;

async function connect() {
  const url = process.env.REDIS_URL;
  if (!url) return null;
  if (shared) return shared;

  const client = createClient({
    url,
    socket: {
      // Быстрый отказ важнее упорства: страница не должна ждать кэш.
      connectTimeout: 1000,
      reconnectStrategy: (attempt) => Math.min(attempt * 200, 5000),
    },
  });
  client.on("error", () => {
    // Молча: обработчик кэша выполняется на каждый запрос, и запись в журнал
    // о недоступном Redis забила бы его целиком.
  });
  shared = client.connect().then(
    () => client,
    () => {
      shared = null;
      return null;
    },
  );
  return shared;
}

module.exports = class RedisCacheHandler {
  constructor(options) {
    this.options = options;
  }

  async get(key) {
    try {
      const client = await connect();
      if (!client) return null;
      const raw = await client.get(PREFIX + key);
      if (!raw) return null;

      const entry = JSON.parse(raw);
      // Метки сверяются с временем последнего сброса: запись, помеченную
      // устаревшей, отдавать нельзя, даже если она ещё не истекла.
      if (Array.isArray(entry.tags) && entry.tags.length > 0) {
        const stamps = await client.mGet(entry.tags.map((tag) => TAG_PREFIX + tag));
        const invalidatedAt = stamps.reduce(
          (latest, value) => Math.max(latest, Number(value) || 0),
          0,
        );
        if (invalidatedAt > entry.lastModified) return null;
      }
      return entry;
    } catch {
      return null;
    }
  }

  async set(key, data, ctx) {
    try {
      const client = await connect();
      if (!client) return;
      const entry = {
        value: data,
        lastModified: Date.now(),
        tags: (ctx && ctx.tags) || [],
      };
      await client.set(PREFIX + key, JSON.stringify(entry), { EX: TTL_SECONDS });
    } catch {
      // Не удалось записать — страница просто отрисуется заново.
    }
  }

  async revalidateTag(tags) {
    const list = [tags].flat().filter(Boolean);
    if (list.length === 0) return;
    try {
      const client = await connect();
      if (!client) return;
      // Отметка времени, а не удаление ключей: перебирать кэш целиком в поисках
      // записей с меткой — операция, стоимость которой растёт с размером сайта.
      // Сравнение при чтении обходится в один mGet.
      const now = String(Date.now());
      await Promise.all(
        list.map((tag) => client.set(TAG_PREFIX + tag, now, { EX: TTL_SECONDS })),
      );
    } catch {
      // Сброс не удался: запись останется до истечения срока.
    }
  }

  resetRequestCache() {}
};
