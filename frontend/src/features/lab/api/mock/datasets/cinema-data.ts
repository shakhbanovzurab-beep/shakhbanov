/**
 * Данные учебной базы кинопроката.
 *
 * Это тот же набор таблиц, что в dvdrental и Pagila: фильм — копия в
 * магазине — прокат — покупатель — адрес — город — страна. Строки собираются
 * детерминированным генератором, а не лежат готовым списком: так файл
 * остаётся читаемым, а данных хватает, чтобы у запроса «кто из актёров чаще
 * снимался в фильмах 1977 года, которые брали в Бразилии» был осмысленный
 * ответ, а не одна строка.
 *
 * Генератор псевдослучайный, но с фиксированным зерном: сервер и браузер
 * получают одни и те же строки, иначе гидратация ломалась бы на первой же
 * таблице. Настоящие данные приедут вместе с PostgreSQL — форма таблиц
 * совпадает, поэтому запросы читателя переживут переезд.
 */

import type { MemoryTable, Row } from "../sql/memory";

/** Линейный конгруэнтный генератор — короткий и воспроизводимый. */
function makeRandom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return state / 2147483648;
  };
}

const random = makeRandom(20260902);

function pick<T>(items: readonly T[]): T {
  return items[Math.floor(random() * items.length)];
}

function table(columns: string[], rows: Row[]): MemoryTable {
  return { columns, rows };
}

const COUNTRIES = [
  "Brazil",
  "Argentina",
  "India",
  "Japan",
  "Germany",
  "Canada",
  "Mexico",
  "Nigeria",
] as const;

const CITY_NAMES: Record<string, [string, string]> = {
  Brazil: ["São Paulo", "Curitiba"],
  Argentina: ["Córdoba", "Rosario"],
  India: ["Pune", "Jaipur"],
  Japan: ["Nagoya", "Sapporo"],
  Germany: ["Leipzig", "Bremen"],
  Canada: ["Halifax", "Kelowna"],
  Mexico: ["Puebla", "Mérida"],
  Nigeria: ["Ibadan", "Kano"],
};

const FIRST_NAMES = [
  "Penelope", "Nick", "Ed", "Jennifer", "Johnny", "Bette", "Grace", "Matthew",
  "Joe", "Christian", "Zero", "Karl", "Uma", "Vivien", "Cuba", "Fred",
  "Helen", "Dan", "Bob", "Lucille", "Kirsten", "Elvis", "Sandra", "Cameron",
];

const LAST_NAMES = [
  "Guiness", "Wahlberg", "Chase", "Davis", "Lollobrigida", "Nicholson", "Mostel",
  "Johansson", "Swank", "Gable", "Cage", "Voight", "Wood", "Bergen", "Olivier",
  "Hopkins", "Tracy", "Torn", "Fawcett", "Ball", "Paltrow", "Marx", "Dench", "Zellweger",
];

const FILM_WORDS = [
  ["Academy", "Airport", "Ancient", "Bright", "Broken", "Crystal", "Desert", "Eagle"],
  ["Dinosaur", "Pollock", "Sunrise", "Harbor", "Lantern", "Circus", "Mirror", "Anthem"],
];

const RATINGS = ["G", "PG", "PG-13", "R", "NC-17"] as const;

// --- Справочники ---------------------------------------------------------

const countryRows: Row[] = COUNTRIES.map((country, index) => ({
  country_id: index + 1,
  country,
}));

const cityRows: Row[] = COUNTRIES.flatMap((country, index) =>
  CITY_NAMES[country].map((city, position) => ({
    city_id: index * 2 + position + 1,
    city,
    country_id: index + 1,
  })),
);

const addressRows: Row[] = Array.from({ length: 48 }, (_, index) => ({
  address_id: index + 1,
  address: `${100 + index} ${pick(["Rua", "Calle", "Street", "Allee"])} ${pick(FILM_WORDS[1])}`,
  district: pick(["Centro", "Norte", "Sul", "Oeste"]),
  // Города раздаются случайно, а не по кругу: иначе во всех странах
  // оказывалось поровну покупателей, и группировка по стране ничего не
  // показывала.
  city_id: 1 + Math.floor(random() * cityRows.length),
  postal_code: String(10000 + index * 7),
}));

const customerRows: Row[] = Array.from({ length: 48 }, (_, index) => ({
  customer_id: index + 1,
  first_name: pick(FIRST_NAMES),
  last_name: pick(LAST_NAMES),
  email: `customer${index + 1}@lab.local`,
  address_id: index + 1,
  active: random() > 0.1,
  create_date: `2005-0${(index % 8) + 1}-1${index % 9}`,
}));

const actorRows: Row[] = Array.from({ length: 24 }, (_, index) => ({
  actor_id: index + 1,
  first_name: FIRST_NAMES[index],
  last_name: LAST_NAMES[index],
}));

const languageRows: Row[] = ["English", "Portuguese", "Japanese", "German"].map((name, index) => ({
  language_id: index + 1,
  name,
}));

// --- Фильмы --------------------------------------------------------------

/**
 * Годы выпуска подобраны так, чтобы 1977-й был заметным, но не единственным:
 * задание про него должно требовать фильтра, а не сводиться ко всей таблице.
 */
const RELEASE_YEARS = [1975, 1976, 1977, 1977, 1977, 1977, 1978, 1979, 1980];

const filmRows: Row[] = Array.from({ length: 36 }, (_, index) => ({
  film_id: index + 1,
  // Пара «прилагательное + существительное» перебирается так, чтобы все
  // названия были разными: повторы мешали бы искать фильм по имени.
  title: `${FILM_WORDS[0][index % 8]} ${FILM_WORDS[1][Math.floor(index / 8) % 8]}`,
  description: "Учебная карточка фильма из набора кинопроката.",
  release_year: RELEASE_YEARS[index % RELEASE_YEARS.length],
  language_id: 1 + Math.floor(random() * 4),
  rental_rate: Number((0.99 + Math.floor(random() * 4)).toFixed(2)),
  length: 70 + Math.floor(random() * 90),
  rating: pick(RATINGS),
}));

/** У фильма от трёх до пяти актёров — как в исходной базе. */
const filmActorRows: Row[] = filmRows.flatMap((film) => {
  const size = 3 + Math.floor(random() * 3);
  const chosen = new Set<number>();
  while (chosen.size < size) chosen.add(1 + Math.floor(random() * actorRows.length));
  return [...chosen].map((actorId) => ({ film_id: film.film_id, actor_id: actorId }));
});

const inventoryRows: Row[] = filmRows.flatMap((film, index) =>
  Array.from({ length: 2 }, (_, copy) => ({
    inventory_id: index * 2 + copy + 1,
    film_id: film.film_id,
    store_id: copy + 1,
  })),
);

const rentalRows: Row[] = Array.from({ length: 520 }, (_, index) => {
  const inventory = inventoryRows[Math.floor(random() * inventoryRows.length)];
  const day = 1 + Math.floor(random() * 27);
  const month = 1 + Math.floor(random() * 12);
  const pad = (value: number) => String(value).padStart(2, "0");
  // Часть прокатов не возвращена: колонка с NULL нужна, чтобы у читателя был
  // повод разобраться с IS NULL и с LEFT JOIN.
  const returned = random() > 0.12;
  return {
    rental_id: index + 1,
    rental_date: `2005-${pad(month)}-${pad(day)}`,
    return_date: returned ? `2005-${pad(month)}-${pad(Math.min(28, day + 3))}` : null,
    inventory_id: inventory.inventory_id,
    customer_id: 1 + Math.floor(random() * customerRows.length),
    amount: Number((0.99 + Math.floor(random() * 6)).toFixed(2)),
  };
});

export const CINEMA_TABLES: MemoryTable[] = [
  table(["actor_id", "first_name", "last_name"], actorRows),
  table(
    ["film_id", "title", "description", "release_year", "language_id", "rental_rate", "length", "rating"],
    filmRows,
  ),
  table(["film_id", "actor_id"], filmActorRows),
  table(["language_id", "name"], languageRows),
  table(["inventory_id", "film_id", "store_id"], inventoryRows),
  table(
    ["rental_id", "rental_date", "return_date", "inventory_id", "customer_id", "amount"],
    rentalRows,
  ),
  table(
    ["customer_id", "first_name", "last_name", "email", "address_id", "active", "create_date"],
    customerRows,
  ),
  table(["address_id", "address", "district", "city_id", "postal_code"], addressRows),
  table(["city_id", "city", "country_id"], cityRows),
  table(["country_id", "country"], countryRows),
];

export const CINEMA_TABLE_NAMES = [
  "actor",
  "film",
  "film_actor",
  "language",
  "inventory",
  "rental",
  "customer",
  "address",
  "city",
  "country",
] as const;
