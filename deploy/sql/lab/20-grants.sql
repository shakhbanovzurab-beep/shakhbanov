-- Права роли чтения на одну учебную базу. Применяется к каждой из них.
--
-- Отнимается всё, выдаётся ровно чтение. Отдельно снимается право на
-- временные таблицы: `CREATE TEMP TABLE` — это запись, и оставить его
-- означало бы оставить и способ израсходовать диск сервера.

\set ON_ERROR_STOP on

REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
REVOKE TEMPORARY ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO lab_reader;

-- Схема public по умолчанию открыта на создание объектов всем. Учебной роли
-- это ни к чему, и остальным тоже.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO lab_reader;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO lab_reader;
-- Таблицы, которые появятся позже, наследуют то же право и ничего больше.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO lab_reader;
