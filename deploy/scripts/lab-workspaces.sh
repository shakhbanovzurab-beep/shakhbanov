#!/bin/sh
# Готовит личные копии учебных баз: роли и шаблоны.
#
# Читатель, который пишет в базу, получает свою копию набора — отдельную
# базу, поднятую из шаблона. Шаблоны и роли под это заводятся здесь, один раз
# на сервер и заново после каждого обновления данных: шаблон — это слепок, и
# устаревший слепок раздавал бы читателям вчерашние данные.
#
#   ./lab-workspaces.sh              — роли и шаблоны для всех наборов
#   ./lab-workspaces.sh dvdrental    — только для названных
#
# Окружение:
#   LAB_PG_CONTAINER        контейнер с PostgreSQL (по умолчанию рабочий)
#   LAB_PG_USER             суперпользователь (по умолчанию postgres)
#   LAB_AUTHOR_PASSWORD     пароль роли, под которой читатель пишет в копию
#   LAB_KEEPER_PASSWORD     пароль роли, которая копии создаёт
set -eu

PG_CONTAINER=${LAB_PG_CONTAINER:-shakhbanov-lab-postgres-1}
PG_USER=${LAB_PG_USER:-postgres}
SQL_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/../sql/lab" && pwd)"
DATABASES=${*:-"dvdrental pagila online_retail online_retail_ii clickstream online_shoppers"}

: "${LAB_AUTHOR_PASSWORD:?нужен LAB_AUTHOR_PASSWORD}"
: "${LAB_KEEPER_PASSWORD:?нужен LAB_KEEPER_PASSWORD}"

psql_run() {
  if [ -n "$PG_CONTAINER" ]; then
    docker exec -i "$PG_CONTAINER" psql -v ON_ERROR_STOP=1 -U "$PG_USER" "$@"
  else
    psql -v ON_ERROR_STOP=1 -U "$PG_USER" "$@"
  fi
}

echo "→ роли lab_author и lab_keeper"
psql_run -d postgres \
  -v author_password="$LAB_AUTHOR_PASSWORD" \
  -v keeper_password="$LAB_KEEPER_PASSWORD" \
  -f - < "$SQL_DIR/30-workspace.sql"

for db in $DATABASES; do
  echo "→ шаблон $db"
  # Копия снимается с общей базы, а к ней подключены читатели. Их соединения
  # простаивают в пуле, и PostgreSQL из-за них отказывается копировать —
  # поэтому перед снятием они разрываются. Для читателя это незаметно: пул
  # открывает соединение заново на следующем запросе.
  psql_run -d postgres -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity
      WHERE datname = '$db' AND pid <> pg_backend_pid()" >/dev/null
  psql_run -d postgres -v db="$db" -v template="${db}__tpl" -f - < "$SQL_DIR/40-template.sql"
done

echo "готово: шаблоны сняты, роли на месте"
