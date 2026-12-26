#!/bin/sh
# Разворачивает учебные базы при первой инициализации кластера.
#
# Запускается docker-entrypoint только на пустом каталоге данных. Каждый набор
# — своя база: dvdrental и pagila совпадают по составу таблиц, и держать их в
# одной схемой пришлось бы переименовывать таблицы, то есть ломать задания.
set -eu

if [ -z "${LAB_READONLY_PASSWORD:-}" ]; then
  echo "initdb-lab: пароль роли чтения не задан, учебные базы не создаются" >&2
  exit 0
fi

SQL_DIR=/docker-entrypoint-initdb.d/sql

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set ON_ERROR_STOP=1 \
  --set password="$LAB_READONLY_PASSWORD" \
  -f "$SQL_DIR/00-role.sql"

# Наборы, у которых есть данные. Остальные объявлены в каталоге приложения и
# честно отвечают, что ещё не подключены, — пустая база выглядела бы рабочей.
for db in dvdrental pagila; do
  createdb --username "$POSTGRES_USER" "$db"
  psql --username "$POSTGRES_USER" --dbname "$db" --set ON_ERROR_STOP=1 \
    -f "$SQL_DIR/10-cinema.sql"
  psql --username "$POSTGRES_USER" --dbname "$db" --set ON_ERROR_STOP=1 \
    --set db="$db" -f "$SQL_DIR/20-grants.sql"
done
