-- Роль, которой лаборатория читает учебные базы.
--
-- Единственная защита от `DROP TABLE` в задании — отсутствие права, а не
-- разбор запроса. Текстовую проверку обходят комментарием, регистром и
-- кодировкой; отсутствующий грант обойти нечем.
--
-- `default_transaction_read_only` стоит первой линией, но защитой не
-- считается: это обычный параметр сессии, и его можно выключить самому себе.
-- Настоящий барьер ниже — в 20-grants.sql.

\set ON_ERROR_STOP on

\if :{?password}
\else
   \echo 'Не задан password роли lab_reader'
   \quit 1
\endif

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_reader') THEN
    CREATE ROLE lab_reader LOGIN;
  END IF;
END
$$;

ALTER ROLE lab_reader
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'password';

-- Умолчания сессии. Потолок времени приложение выставляет на каждый запрос
-- своим значением, но и без него запрос читателя не должен держать сервер:
-- вкладку закрывают, а запрос остаётся.
ALTER ROLE lab_reader SET default_transaction_read_only = on;
ALTER ROLE lab_reader SET statement_timeout = '10s';
ALTER ROLE lab_reader SET lock_timeout = '2s';
ALTER ROLE lab_reader SET idle_in_transaction_session_timeout = '15s';
-- Учебный запрос не должен уводить сервер в параллельный план на всех ядрах.
ALTER ROLE lab_reader SET max_parallel_workers_per_gather = 0;
