-- Роли личных копий: кто пишет в учебные данные и кто эти копии заводит.
--
-- Роль чтения (`lab_reader`) остаётся тем, чем была: у неё нет права на
-- запись ни в одной общей базе, и открывать его нельзя — базы общие, и запись
-- одного портила бы разбор остальным.
--
-- Учиться на `INSERT`, `DELETE`, `DROP` при этом надо, и учиться на настоящей
-- базе. Поэтому у читателя, который пишет, появляется своя копия набора —
-- отдельная база, поднятая из шаблона. Границей служит не грант внутри общей
-- базы, а сама база: перейти в чужую из SQL нельзя вовсе, межбазовых ссылок
-- в PostgreSQL нет, а расширения, которые их дают (dblink, postgres_fdw),
-- ставятся только суперпользователем.
--
-- Ролей две, и разделены они намеренно:
--   `lab_author` — под ней исполняется код читателя в его копии. Ни CREATEDB,
--                  ни CREATEROLE: даже сломав всё в своей базе, читатель не
--                  заведёт новых и не доберётся до чужих.
--   `lab_keeper` — под ней приложение создаёт и удаляет копии. Кода читателя
--                  под ней не исполняется никогда.

\set ON_ERROR_STOP on

\if :{?author_password}
\else
   \echo 'Не задан author_password роли lab_author'
   \quit 1
\endif

\if :{?keeper_password}
\else
   \echo 'Не задан keeper_password роли lab_keeper'
   \quit 1
\endif

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_author') THEN
    CREATE ROLE lab_author LOGIN;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_keeper') THEN
    CREATE ROLE lab_keeper LOGIN;
  END IF;
END
$$;

ALTER ROLE lab_author
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'author_password';

-- Умолчания те же, что у роли чтения, кроме одного: транзакция не только для
-- чтения. Потолки времени остаются — учебная ячейка не должна держать сервер.
ALTER ROLE lab_author SET statement_timeout = '10s';
ALTER ROLE lab_author SET lock_timeout = '2s';
ALTER ROLE lab_author SET idle_in_transaction_session_timeout = '15s';
ALTER ROLE lab_author SET max_parallel_workers_per_gather = 0;

-- Создатель копий. Право одно — CREATEDB; ни ролей заводить, ни читать чужое
-- он не может, а код читателя под ним не исполняется вовсе.
ALTER ROLE lab_keeper
  NOSUPERUSER CREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'keeper_password';

ALTER ROLE lab_keeper SET statement_timeout = '120s';

-- Копия заводится сразу во владении роли записи, иначе читатель не смог бы в
-- своей же базе ни удалить таблицу, ни изменить её. Назначить владельцем чужую
-- роль PostgreSQL разрешает только тому, кто вправе ею стать, — отсюда
-- членство. Обратного членства нет и быть не должно: право `CREATEDB` не
-- должно доставаться роли, под которой исполняется код читателя.
GRANT lab_author TO lab_keeper;
