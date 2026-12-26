import { describe, expect, it } from "vitest";

import { getDatabase } from "../datasets";
import { parseSql, runSelect } from "./execute";

/**
 * Учебный SQL-движок: характеризационный набор перед разрезом.
 *
 * Корпус запросов к учебной базе проката покрывает грамматику и вычисление:
 * выборку и сортировку, соединения всех видов, группировку с HAVING,
 * функции, CASE, подзапросы, CTE с UNION — и ошибки синтаксиса и
 * исполнения. Снимок фиксирует колонки и строки каждого ответа.
 */

const CORPUS = [
  "SELECT * FROM language",
  "SELECT title, length FROM film WHERE length > 100 ORDER BY length DESC, title LIMIT 5",
  "SELECT title FROM film ORDER BY title LIMIT 3 OFFSET 2",
  "SELECT title FROM film ORDER BY film_id DESC LIMIT ALL OFFSET 33 ROWS",
  "SELECT rating, COUNT(*) AS n, AVG(length) AS avg_len, MIN(rental_rate) AS lo, MAX(rental_rate) AS hi, SUM(length) AS total FROM film GROUP BY rating HAVING COUNT(*) > 2 ORDER BY n DESC, rating",
  "SELECT DISTINCT rating FROM film ORDER BY rating",
  "SELECT a.first_name, a.last_name, f.title FROM actor a JOIN film_actor fa ON fa.actor_id = a.actor_id INNER JOIN film f ON f.film_id = fa.film_id WHERE f.length > 120 ORDER BY a.last_name, f.title LIMIT 8",
  "SELECT c.city, co.country FROM city c LEFT JOIN country co ON co.country_id = c.country_id ORDER BY c.city LIMIT 6",
  "SELECT co.country, c.city FROM city c RIGHT JOIN country co ON co.country_id = c.country_id ORDER BY co.country, c.city NULLS FIRST LIMIT 6",
  "SELECT c.city, co.country FROM city c FULL OUTER JOIN country co ON co.country_id = c.country_id ORDER BY 1 LIMIT 3",
  "SELECT COUNT(*) AS pairs FROM language CROSS JOIN country",
  "SELECT title, CASE WHEN length < 80 THEN 'short' WHEN length BETWEEN 80 AND 140 THEN 'mid' ELSE 'long' END AS kind FROM film WHERE rating IN ('PG', 'G', 'R') AND title LIKE '%a%' ORDER BY title LIMIT 6",
  "SELECT UPPER(first_name) AS up, LOWER(last_name) AS low, LENGTH(email) AS len, CHAR_LENGTH(first_name) AS chars, CONCAT(first_name, ' ', last_name) AS full_name, CONCAT_WS('-', first_name, last_name) AS ws, TRIM('  x  ') AS t, SUBSTRING(email, 1, 5) AS sub, SUBSTR(email, 3) AS tail, COALESCE(NULL, email) AS co, NULLIF(active, 1) AS nul FROM customer ORDER BY customer_id LIMIT 3",
  "SELECT ABS(-3) AS a, ROUND(3.14159, 2) AS r, ROUND(2.5) AS r0, FLOOR(2.7) AS f, CEIL(2.1) AS c, CEILING(-2.1) AS c2, 7 % 3 AS m, 7 / 2 AS d, 7.0 / 2 AS fd, -length AS neg FROM film ORDER BY film_id LIMIT 2",
  "SELECT EXTRACT(MONTH FROM rental_date) AS month, COUNT(*) AS n, ROUND(SUM(amount), 2) AS revenue FROM rental GROUP BY EXTRACT(MONTH FROM rental_date) ORDER BY month",
  "SELECT customer_id, STRING_AGG(first_name, ', ') AS names FROM customer WHERE customer_id < 4 GROUP BY customer_id ORDER BY customer_id",
  "SELECT store_id, ARRAY_AGG(film_id) AS films FROM inventory WHERE film_id < 4 GROUP BY store_id ORDER BY store_id",
  "SELECT title FROM film WHERE film_id IN (SELECT film_id FROM inventory WHERE store_id = 1) ORDER BY title LIMIT 5",
  "SELECT first_name FROM customer c WHERE EXISTS (SELECT 1 FROM rental r WHERE r.customer_id = c.customer_id AND r.amount > 9) ORDER BY first_name LIMIT 5",
  "SELECT title FROM film WHERE EXISTS (SELECT 1 FROM rental WHERE amount > 9) ORDER BY title LIMIT 2",
  "SELECT first_name FROM customer WHERE NOT active = 1 OR email IS NULL ORDER BY first_name",
  "SELECT title FROM film WHERE rating NOT IN ('PG') AND length NOT BETWEEN 60 AND 170 AND title NOT LIKE 'Z%' ORDER BY title LIMIT 4",
  "WITH long_films AS (SELECT title FROM film WHERE length > 160) SELECT title FROM long_films UNION SELECT name FROM language ORDER BY title",
  "SELECT name FROM language UNION ALL SELECT name FROM language ORDER BY name LIMIT 5",
  "SELECT (SELECT COUNT(*) FROM film) AS films, (SELECT MAX(amount) FROM rental) AS top_amount",
  "SELECT 1 + 2 * 3 AS calc, 'a' || 'b' AS glued, TRUE AS yes, NULL AS nothing",
  "SELEC * FROM film",
  "SELECT title FROM film WHERE",
  "SELECT * FROM missing_table",
  "SELECT no_such_column FROM film",
  "SELECT film_id FROM film JOIN inventory ON inventory.film_id = film.film_id",
  "SELECT 1 / 0 AS boom",
  "SELECT rating, title FROM film GROUP BY rating",
];

describe("учебный SQL", () => {
  it("отвечает на корпус запросов так же, как прежде", () => {
    const database = getDatabase("dvdrental");
    if (database === null) throw new Error("нет учебной базы");
    const answers = CORPUS.map((sql) => {
      try {
        const result = runSelect(parseSql(sql), database);
        return { sql, columns: result.columns, rows: result.rows };
      } catch (error) {
        const failure = error as Error & { at?: number };
        return { sql, error: failure.name, message: failure.message, at: failure.at ?? null };
      }
    });
    expect(answers).toMatchSnapshot();
  });
});
