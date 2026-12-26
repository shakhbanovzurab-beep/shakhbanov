-- Шаблон одной учебной базы: из него поднимаются личные копии читателей.
--
-- Шаблон нужен отдельной базой, а не копированием общей напрямую. PostgreSQL
-- отказывается копировать базу, к которой кто-то подключён, а к общей
-- подключены все читатели сразу: копия срывалась бы ровно тогда, когда она
-- нужна. К шаблону не подключается никто и никогда — он только источник.
--
-- Владелец объектов внутри — `lab_author`. Копия наследует владельцев как
-- есть, и без этого шага читатель в собственной базе не смог бы ни удалить
-- таблицу, ни изменить её: она принадлежала бы не ему.

\set ON_ERROR_STOP on

-- Прежний слепок снимается целиком: он мог устареть вместе с данными.
-- Признак шаблона сперва убирается — базу с ним PostgreSQL удалять
-- отказывается, и повторный запуск скрипта иначе падал бы на второй раз.
SELECT format('ALTER DATABASE %I WITH IS_TEMPLATE = false', datname)
FROM pg_database
WHERE datname = :'template'
\gexec

DROP DATABASE IF EXISTS :"template" WITH (FORCE);
CREATE DATABASE :"template" TEMPLATE :"db" OWNER lab_keeper;

\connect :"template"

ALTER SCHEMA public OWNER TO lab_author;
GRANT ALL ON SCHEMA public TO lab_author;

DO $$
DECLARE
  target record;
BEGIN
  FOR target IN
    SELECT c.relname, c.relkind
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
  LOOP
    EXECUTE format(
      CASE target.relkind
        WHEN 'S' THEN 'ALTER SEQUENCE public.%I OWNER TO lab_author'
        WHEN 'v' THEN 'ALTER VIEW public.%I OWNER TO lab_author'
        WHEN 'm' THEN 'ALTER MATERIALIZED VIEW public.%I OWNER TO lab_author'
        ELSE 'ALTER TABLE public.%I OWNER TO lab_author'
      END,
      target.relname
    );
  END LOOP;
END
$$;

\connect postgres

-- Шаблоном база объявляется в самом конце: до этого её надо было изменять.
-- Заодно это запрещает удалить её обычным `DROP DATABASE` по ошибке.
ALTER DATABASE :"template" WITH IS_TEMPLATE = true;
REVOKE ALL ON DATABASE :"template" FROM PUBLIC;
