-- Права в управляемой базе (Timeweb Cloud, Россия).
--
-- Здесь нет суперпользователя и нет права создавать роли с доступом к базе:
-- `shk_app` и `shk_readonly` заводятся в панели хостинга, а этот файл
-- выполняет владелец схемы — пользователь миграций (`POSTGRESQL_USER`). Он
-- же владеет всеми таблицами: в управляемой базе передать схему отдельной
-- роли `shk_migrate`, как было в локальном кластере, нельзя — у владельца
-- базы на это нет права передачи.
--
-- Таймауты, которые в локальном кластере стояли на ролях, здесь едут в самом
-- подключении (`APP_SESSION_LIMITS` в `core/config.py`): настройки роли из
-- панели менять нельзя.
--
-- Скрипт идемпотентен: GRANT уже выданного права ничего не меняет.

\set ON_ERROR_STOP on

-- Приложению — данные, но не структура.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO shk_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO shk_app;
-- Копиям и мониторингу — только чтение; последовательности нужны pg_dump,
-- чтобы записать их текущие значения.
GRANT SELECT ON ALL TABLES IN SCHEMA public TO shk_readonly;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO shk_readonly;

-- То же для того, что Alembic создаст позже: иначе каждая новая миграция
-- требовала бы ручного GRANT, и однажды его бы забыли.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO shk_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO shk_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT ON TABLES TO shk_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT ON SEQUENCES TO shk_readonly;
